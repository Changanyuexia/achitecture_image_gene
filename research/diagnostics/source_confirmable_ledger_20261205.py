"""Task A (2026-12-05): per-requirement ledger for newTest12 x {Text2Arch, Qwen8B} cached drafts.

Zero model calls.  Reuses (does not rewrite):
  reserved_opportunity12 records (reference-edge kinds under the official .5 matching),
  reserved_endpoint_audit12 edge_impact + review rows (128 endpoint weak reviews, quotes),
  reserved_matched_gap_review (16 matched gaps), plus the new single-agent mapping
  annotations/claude_requirement_mapping_20261205.json (20 path-only edges + 16 gap mapping).
Writes a new versioned directory only.
"""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'research/results'
A = ROOT / 'research/annotations'
OUT = R / 'primmorph_source_confirmable_requirements12_20261205_v1'
IN = dict(
    records=R / 'primmorph_reserved_opportunity12_20261202_v1/records.json',
    impacts=R / 'primmorph_reserved_endpoint_audit12_20261202_v1/edge_impact_readout.json',
    reviews=R / 'primmorph_reserved_endpoint_audit12_20261202_v1/review_readout.json',
    gaps=A / 'reserved_matched_gap_review_20261202.json',
    mapping=A / 'claude_requirement_mapping_20261205.json')
UNMATCHED = {'explicit_absence': 'C1', 'granularity_or_carrier': 'C2', 'representation_present': 'C2',
             'reference_detail_not_established': 'C4', 'uncertain_correspondence': 'unknown'}
CLASSES = ('satisfied_direct', 'C1', 'C2', 'C3', 'C4', 'C5', 'unknown')


def load(p):
    return json.loads(Path(p).read_text())


def main():
    records, impacts = load(IN['records']), load(IN['impacts'])['records']
    reviews, gaps, mapping = load(IN['reviews'])['rows'], load(IN['gaps'])['rows'], load(IN['mapping'])
    quote = {(r['arm'], int(r['index']), r['reference_id']): (r['source_quote'], r['source_support'], r['prediction_status'], r['prediction_ids'])
             for r in reviews}
    imp = defaultdict(list)
    for r in impacts:
        imp[(r['arm'], r['index'], r['source'], r['target'])].append(r)
    gapmap = {(g['arm'], g['index'], g['source'], g['target']): g for g in mapping['matched_gap_mapping']}
    gaprev = {(g['arm'], g['index'], g['source'], g['target']): g for g in gaps}
    pathmap = defaultdict(list)
    for g in mapping['path_only']:
        pathmap[(g['arm'], g['index'], g['ref'][0], g['ref'][1])].append(g)
    ledger, used = [], Counter()
    for rec in records:
        arm, idx = rec['arm'], rec['index']
        if not rec['valid']:
            ledger.append(dict(arm=arm, index=idx, source_id=rec['id'], cls='C5', kind='invalid_draft'))
            continue
        for e in rec['diagnosis']['reference_edge_records']:
            row = dict(arm=arm, index=idx, source_id=rec['id'], ref_source=e['source_label'], ref_target=e['target_label'],
                       kind=e['kind'], draft_source=e['prediction_source'], draft_target=e['prediction_target'],
                       draft_path=e['prediction_path'])
            if e['kind'] == 'direct_recovered':
                row.update(cls='satisfied_direct', provenance='official .5 matching; text support not separately audited')
            elif e['kind'] == 'unmatched_endpoint':
                key = (arm, idx, e['source'], e['target'])
                item = imp[key][used[key]]; used[key] += 1
                row.update(cls=UNMATCHED[item['category']], category=item['category'], flags=item['flags'],
                           provenance='reserved_endpoint_audit12 weak review (2026-12-02)',
                           evidence=[dict(endpoint=x, quote=quote.get((arm, idx, x), (None,))[0],
                                          source_support=quote.get((arm, idx, x), (None, None))[1],
                                          representation=quote.get((arm, idx, x), (None, None, None))[2],
                                          draft_candidates=quote.get((arm, idx, x), (None, None, None, None))[3])
                                     for x in item['reviewed_endpoints']])
            elif e['kind'] == 'matched_endpoints_no_path':
                key = (arm, idx, e['source'], e['target'])
                g = gapmap[key]; used[('gap',) + key] += 1
                row.update(cls=g['class'], flag=g.get('flag'), basis=g['basis'], quote=gaprev[key]['quote'],
                           provenance='matched_gap_review 2026-12-02 decision mapped by Claude 2026-12-05')
            elif e['kind'] == 'path_only_not_direct':
                key = (arm, idx, e['source_label'], e['target_label'])
                g = pathmap[key][used[('path',) + key]]; used[('path',) + key] += 1
                row.update(cls=g['class'], flag=g.get('flag'), quote=g['quote'], reason=g['reason'],
                           provenance='new single-agent review Claude 2026-12-05')
            else:
                raise ValueError(e['kind'])
            ledger.append(row)
    # every annotation consumed exactly once
    assert sum(v for k, v in used.items() if k[0] == 'path') == len(mapping['path_only'])
    assert sum(v for k, v in used.items() if k[0] == 'gap') == len(mapping['matched_gap_mapping'])
    assert sum(v for k, v in used.items() if k[0] not in ('path', 'gap')) == len(impacts)

    edge_f1 = {(r['arm'], r['index']): r['metrics']['edge_f1'] for r in records if r['valid']}
    summary = dict(arms={}, boundary=(
        'Reference-edge requirements only (recall side). Agent weak labels, not human gold. '
        'satisfied_direct edges were not separately audited for text support. C2 counted as satisfied only in '
        'the lenient variant (coarser representation is not proven correct). Unknown kept separate; '
        'the pessimistic variant counts unknown as unsatisfied requirements. Official Edge F1 also penalises '
        'extra predicted edges; the two scores answer different questions and are shown side by side.'))
    table = []
    for arm in ('text2arch', 'qwen8b'):
        rows = [r for r in ledger if r['arm'] == arm]
        counts = Counter(r['cls'] for r in rows)
        per = defaultdict(Counter)
        for r in rows:
            per[r['index']][r['cls']] += 1
        def score(c, lenient, pessimistic):
            den = c['satisfied_direct'] + c['C1'] + c['C2'] + c['C3'] + c['C5'] + (c['unknown'] if pessimistic else 0)
            num = c['satisfied_direct'] + (c['C2'] if lenient else 0)
            return None if den == 0 else num / den
        variants = {}
        for name, lenient, pess in (('strict', False, False), ('lenient', True, False),
                                    ('strict_pessimistic', False, True), ('lenient_pessimistic', True, True)):
            vals = [score(per[i], lenient, pess) for i in sorted(per)]
            defined = [v for v in vals if v is not None]
            micro = score(counts, lenient, pess)
            variants[name] = dict(macro_mean=statistics.mean(defined) if defined else None,
                                  defined_sources=len(defined), undefined_sources=len(vals) - len(defined), micro=micro)
        summary['arms'][arm] = dict(reference_edges=len(rows), classes={k: counts.get(k, 0) for k in CLASSES},
                                    official_edge_f1_mean=statistics.mean(v for (a, _), v in edge_f1.items() if a == arm),
                                    source_confirmable=variants,
                                    per_source={str(i): dict(per[i], edge_f1=edge_f1[(arm, i)]) for i in sorted(per)})
        for i in sorted(per):
            table.append(dict(arm=arm, index=i, edge_f1=round(edge_f1[(arm, i)], 4),
                              **{k: per[i].get(k, 0) for k in CLASSES},
                              strict=None if score(per[i], False, False) is None else round(score(per[i], False, False), 4),
                              lenient=None if score(per[i], True, False) is None else round(score(per[i], True, False), 4)))
    summary['class_source_counts'] = {arm: {c: len({r['index'] for r in ledger if r['arm'] == arm and r['cls'] == c}) for c in CLASSES}
                                      for arm in ('text2arch', 'qwen8b')}
    summary['inputs'] = {k: hashlib.sha256(Path(p).read_bytes()).hexdigest() for k, p in IN.items()}
    OUT.mkdir(exist_ok=False)
    (OUT / 'ledger.json').write_text(json.dumps(ledger, ensure_ascii=False, indent=1))
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    with open(OUT / 'per_source.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader(); w.writerows(table)
    print(json.dumps({a: dict(classes=v['classes'], edge_f1=round(v['official_edge_f1_mean'], 6),
                              **{k: {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in s.items()}
                                 for k, s in v['source_confirmable'].items()})
                      for a, v in summary['arms'].items()}, indent=1))
    print(json.dumps(summary['class_source_counts']))


if __name__ == '__main__':
    main()
