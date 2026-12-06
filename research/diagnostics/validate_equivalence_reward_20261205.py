"""Step-0 validation of equivalence_aware_reward_20261205 (CPU only, no model calls).

(1) Item level on the 24 cached newTest12 drafts (Text2Arch + Qwen8B): do per-requirement verdicts separate
    C2 (present under another name/granularity, weak agent labels) from C3 (correspondence ok, relation wrong)
    and C1 (text-explicit, missing)?  Edge-F1's per-item verdict for every non-direct row is 0 by construction;
    a stronger control is "official .5 label matching + any directed path" (the path_only kind).
(2) Synthetic: equivalence transforms vs true errors on the 12 reference graphs; our reward vs official Edge F1.
Writes research/results/primmorph_equivalence_reward_step0_20261205_v1/ (new, immutable).
"""
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import equivalence_aware_reward_20261205 as R  # noqa: E402
from research.diagnostics import evaluate_text2arch_checkpoint_pilot as previous  # noqa: E402

RES = ROOT / 'research/results'
OUT = RES / 'primmorph_equivalence_reward_step0_20261205_v1'
LEDGER = RES / 'primmorph_source_confirmable_requirements12_20261205_v1/ledger.json'
RECORDS = RES / 'primmorph_reserved_opportunity12_20261202_v1/records.json'
RAW = RES / 'primmorph_reserved_drafts24_20261119_v3/bundle/raw'
REFS = RES / 'primmorph_development_contract12_20261119_v3/references'
CONFIRMABLE = {'satisfied_direct', 'C1', 'C2', 'C3'}
spec = importlib.util.spec_from_file_location('official_metric', previous.METRIC)
metric = importlib.util.module_from_spec(spec); spec.loader.exec_module(metric)


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def auc(pos, neg):
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def draft_dot(arm, index):
    raw = json.loads((RAW / arm / f'{index:02d}.json').read_text())
    if raw.get('status') != 'ok':
        return None
    try:
        dot = previous.decode_transport(raw['completion'])
    except ValueError:
        dot = ''
    return dot or None


def requirement_sets(ledger, descs):
    by = defaultdict(lambda: defaultdict(set))
    for r in ledger:
        if r.get('ref_source') is None:
            continue
        by[r['source_id']][(r['ref_source'], r['ref_target'])].add(r['cls'])
    reqs = {}
    for sid, edges in by.items():
        rel = sorted(e for e, cls in edges.items() if cls & CONFIRMABLE and 'C4' not in cls)
        ents = sorted({x for e in rel for x in e})
        reqs[sid] = R.Requirements(ents, rel, descs[sid])
    return reqs


def item_level():
    ledger = json.loads(LEDGER.read_text())
    records = json.loads(RECORDS.read_text())
    descs = {r['id']: r['source_description'].replace('|', '\n') for r in records}
    reqs = requirement_sets(ledger, descs)
    out, per_draft = [], {}
    for rec in records:
        arm, idx, sid = rec['arm'], int(rec['index']), rec['id']
        dot = draft_dot(arm, idx)
        g = R.parse_dot(dot) if dot else None
        res = R.reward(reqs[sid], g)
        per_draft[(arm, idx)] = dict(arm=arm, index=idx, source_id=sid, reward=res['reward'], status=res['status'],
                                     official_edge_f1=(rec['metrics'] if isinstance(rec['metrics'], dict) else eval(rec['metrics']) if rec['metrics'] else {}).get('edge_f1'))
        verdict = {(r['source'], r['target']): r for r in res['relations']}
        for row in ledger:
            if row['arm'] != arm or int(row['index']) != idx or row.get('ref_source') is None:
                continue
            v = verdict.get((row['ref_source'], row['ref_target']))
            out.append(dict(arm=arm, index=idx, source_id=sid, ref=[row['ref_source'], row['ref_target']],
                            cls=row['cls'], kind=row['kind'], in_requirement_set=v is not None,
                            ours=v['score'] if v else None, ours_verdict=v['verdict'] if v else None,
                            edge_f1_item=1.0 if row['kind'] == 'direct_recovered' else 0.0,
                            label_path_item=1.0 if row['kind'] in ('direct_recovered', 'path_only_not_direct') else 0.0))
    return out, list(per_draft.values())


def summarize_items(items):
    s = {}
    for name in ('ours', 'edge_f1_item', 'label_path_item'):
        val = lambda c: [i[name] for i in items if i['cls'] == c and i['ours'] is not None]
        s[name] = dict(auc_C2_vs_C3=auc(val('C2'), val('C3')), auc_C2_vs_C1=auc(val('C2'), val('C1')),
                       auc_C2_vs_C1C3=auc(val('C2'), val('C1') + val('C3')),
                       mean={c: (sum(val(c)) / len(val(c)) if val(c) else None) for c in sorted(CONFIRMABLE)},
                       n={c: len(val(c)) for c in sorted(CONFIRMABLE)})
    s['verdicts_by_class'] = {c: dict(Counter(i['ours_verdict'] for i in items if i['cls'] == c)) for c in sorted(CONFIRMABLE)}
    s['C3_rows'] = [i for i in items if i['cls'] == 'C3']
    return s


# ------------------------------------------------------------------------------------- synthetic
HALLUC = ['Quantum Annealer', 'Blockchain Ledger', 'Weather Station', 'Coffee Grinder', 'Satellite Uplink']


def esc(lab):
    return lab.replace('\\', '\\\\').replace('"', '\\"')


def to_dot(g):
    ids = {v: f'n{i}' for i, v in enumerate(g.labels)}
    lines = ['digraph {'] + [f'  {ids[v]} [label="{esc(lab)}"]' for v, lab in g.labels.items()]
    lines += [f'  {ids[u]} -> {ids[v]}' for u, v in g.edges]
    return '\n'.join(lines + ['}'])


def transforms(g, desc, rng):
    """Return {name: Graph or None}. Each transform touches one random location."""
    labels, edges = dict(g.labels), list(g.edges)
    out = {}
    pairs = R.text_aliases(desc)
    cand = [(v, b) for v, lab in labels.items() for a, b in pairs if R.sim(lab, a) >= 0.8 and R.sim(lab, b) < 0.8]
    cand += [(v, a) for v, lab in labels.items() for a, b in pairs if R.sim(lab, b) >= 0.8 and R.sim(lab, a) < 0.8]
    if cand:
        v, alias = rng.choice(cand)
        out['equiv_text_alias'] = R.Graph(dict(labels, **{v: alias}), edges)
    else:
        out['equiv_text_alias'] = None
    out['equiv_id_shuffle'] = R.Graph(dict(rng.sample(sorted(labels.items()), len(labels))), rng.sample(edges, len(edges)))
    mids = [v for v in labels if any(e[1] == v for e in edges) and any(e[0] == v for e in edges)]
    if mids:
        v = rng.choice(mids)
        l2 = {k: x for k, x in labels.items() if k != v}
        l2[v + '__a'], l2[v + '__b'] = labels[v] + ' stage 1', labels[v] + ' stage 2'
        e2 = [(u, v + '__a') if w == v else (v + '__b', w) if u == v else (u, w) for u, w in edges] + [(v + '__a', v + '__b')]
        out['equiv_split'] = R.Graph(l2, e2)
    else:
        out['equiv_split'] = None
    indeg, outdeg = Counter(w for _, w in edges), Counter(u for u, _ in edges)
    merge = [(u, w) for u, w in edges if outdeg[u] == 1 and indeg[w] == 1 and u != w]
    if merge:
        u, w = rng.choice(merge)
        m = u + '__m'
        l2 = {k: x for k, x in labels.items() if k not in (u, w)}
        l2[m] = labels[u] + ' / ' + labels[w]
        ren = lambda x: m if x in (u, w) else x
        out['equiv_merge'] = R.Graph(l2, [(ren(a), ren(b)) for a, b in edges if (a, b) != (u, w)])
    else:
        out['equiv_merge'] = None
    if edges:
        k = rng.randrange(len(edges)); u, w = edges[k]
        out['equiv_carrier_path'] = R.Graph(dict(labels, carrier__='features'),
                                            edges[:k] + [(u, 'carrier__'), ('carrier__', w)] + edges[k + 1:])
        out['err_drop_edge'] = R.Graph(labels, edges[:k] + edges[k + 1:])
        out['err_reverse_edge'] = R.Graph(labels, edges[:k] + [(w, u)] + edges[k + 1:])
        others = [x for x in labels if x not in (u, w) and (u, x) not in edges]
        out['err_rewire_edge'] = R.Graph(labels, edges[:k] + [(u, rng.choice(others))] + edges[k + 1:]) if others else None
    v = rng.choice(sorted(labels))
    out['err_drop_node'] = R.Graph({k: x for k, x in labels.items() if k != v}, [e for e in edges if v not in e])
    h = next(x for x in HALLUC if not set(R.tokens(x)) & set(R.tokens(desc)))
    out['err_hallucinated_node'] = R.Graph(dict(labels, halluc__=h), edges + [(rng.choice(sorted(labels)), 'halluc__')])
    return out


def synthetic(reps=5):
    records = json.loads(RECORDS.read_text())
    descs, rows = {}, []
    for r in records:
        descs[int(r['index'])] = r['source_description'].replace('|', '\n')
    for idx, desc in sorted(descs.items()):
        gold_dot = previous.normalize_dot((REFS / f'{idx:02d}.dot').read_text().strip().strip('"'))
        g = R.parse_dot(gold_dot)
        if g is None:
            rows.append(dict(index=idx, status='reference_unparsable')); continue
        req = R.Requirements(sorted(set(g.labels.values())), sorted({(g.labels[u], g.labels[v]) for u, v in g.edges if u != v}), desc)
        base = R.reward(req, g)['reward']
        base_f1 = metric.calculate_graph_metrics(gold_dot, to_dot(g), .5)['edge_f1']
        for rep in range(reps):
            rng = random.Random(f'{idx}:{rep}:20261205')
            for name, t in transforms(g, desc, rng).items():
                if t is None:
                    rows.append(dict(index=idx, rep=rep, transform=name, status='not_applicable')); continue
                ours = R.reward(req, t)['reward']
                f1 = metric.calculate_graph_metrics(gold_dot, to_dot(t), .5)
                rows.append(dict(index=idx, rep=rep, transform=name, status='ok', ours_delta=ours - base,
                                 edge_f1_delta=(f1['edge_f1'] if f1 else 0.0) - base_f1, base=base, base_edge_f1=base_f1))
    summary = {}
    for name in sorted({r['transform'] for r in rows if 'transform' in r}):
        ok = [r for r in rows if r.get('transform') == name and r['status'] == 'ok']
        na = sum(1 for r in rows if r.get('transform') == name and r['status'] != 'ok')
        if not ok:
            summary[name] = dict(n=0, not_applicable=na); continue
        d = dict(n=len(ok), not_applicable=na)
        for m in ('ours_delta', 'edge_f1_delta'):
            vals = [r[m] for r in ok]
            d[m] = dict(mean=sum(vals) / len(vals), invariant_frac=sum(abs(v) <= 0.02 for v in vals) / len(vals),
                        drop_frac=sum(v < -0.005 for v in vals) / len(vals))
        summary[name] = d
    return rows, summary


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    items, drafts = item_level()
    item_summary = summarize_items(items)
    syn_rows, syn_summary = synthetic()
    OUT.mkdir(parents=True)
    (OUT / 'item_rows.json').write_text(json.dumps(items, ensure_ascii=False, indent=1))
    (OUT / 'draft_rewards.json').write_text(json.dumps(drafts, ensure_ascii=False, indent=1))
    (OUT / 'synthetic_rows.json').write_text(json.dumps(syn_rows, ensure_ascii=False, indent=1))
    summary = dict(item=item_summary, synthetic=syn_summary,
                   params=dict(tau=R.TAU, delta=R.DELTA, max_path=R.MAX_PATH, weights=R.WEIGHTS),
                   inputs={str(p.relative_to(ROOT)): digest(p) for p in (LEDGER, RECORDS, Path(R.__file__))},
                   boundary=('C1/C2/C3 labels are single-agent weak reviews (Claude 12-02/12-05), not human gold; '
                             'the reviewer used alias/path intuitions similar to this reward, so item AUC is '
                             'agreement with that review, not independent validity. Requirement sets use reference '
                             'labels restricted to text-confirmable rows. Synthetic transforms are constructed. '
                             'No model/API/GPU.'))
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(dict(item={k: v for k, v in item_summary.items() if k != 'C3_rows'}, synthetic=syn_summary), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
