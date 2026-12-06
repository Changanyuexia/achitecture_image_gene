"""Convention-library evidence mining from round-1 training sources (2026-12-06, task 3d). CPU only.
Data: primmorph_selector_train_20261205_v1 (800 training-split sources, 8 r0 drafts each, labels.jsonl).
Asserts no id overlap with dev40 or holdout100. For each source with a parsable best and worst draft (by Edge F1
against its own training reference), computes structural features of reference/best/worst and, via the official
strict matching (tau .5), the normalized labels of unmatched reference nodes (missed) and unmatched predicted nodes
(spurious) in the BEST draft. Writes research/results/convention_mining_20261206_v1/evidence.json, which is the input
for the hand-written research/results/convention_library_v0_20261206.json."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RUN = ROOT / 'research/results/primmorph_selector_train_20261205_v1'
OUT = ROOT / 'research/results/convention_mining_20261206_v1'
NUM = re.compile(r'\d')


def feats(g, GM):
    labs = [GM.normalize_label(str(g.nodes[n].get('label', n)).strip('"')) for n in g.nodes()]
    edges = list(g.edges())
    return dict(nodes=len(labs), edges=len(edges), mean_label_words=statistics.mean(len(l.split()) for l in labs) if labs else 0,
                frac_numbered=sum(bool(NUM.search(l)) for l in labs) / len(labs) if labs else 0,
                dup_label_frac=1 - len(set(labs)) / len(labs) if labs else 0,
                self_loops=sum(u == v for u, v in edges),
                isolated=sum(1 for n in g.nodes() if g.degree(n) == 0),
                edge_labels=sum(1 for *_, d in g.edges(data=True) if d.get('label')) if edges else 0)


def one(k):
    from research.diagnostics import mbr_select_dev40_20261205 as M
    from research.diagnostics import edge_f1_canonical_20261206 as C
    from research.scripts.prepare_text2arch_manual_pilot import normalize_dot
    GM = C.GM
    src = json.loads((RUN / 'train_sources_private.json').read_text())[k]
    lab = json.loads((RUN / 'labels.jsonl').read_text().splitlines()[k])
    raw = json.loads((RUN / 'remote_out/raw' / f'{k:04d}.json').read_text())
    ss = [(i, s) for i, s in enumerate(lab.get('samples') or []) if s.get('parsable')]
    if len(ss) < 2:
        return dict(k=k, status='too_few_parsable')
    best = max(ss, key=lambda x: (x[1]['edge_f1'], x[1]['node_f1']))
    worst = min(ss, key=lambda x: (x[1]['edge_f1'], x[1]['node_f1']))
    gold = normalize_dot(src['dot'].strip().strip('"'))
    gg = C.parse(gold)
    if gg is None:
        return dict(k=k, status='gt_unparsable')
    res = dict(k=k, id=src['id'], status='ok', best_edge=best[1]['edge_f1'], worst_edge=worst[1]['edge_f1'], ref=feats(gg, GM))
    for name, (i, _) in (('best', best), ('worst', worst)):
        pg = C.parse(M.dot_of(raw['drafts'][i]['completion']))
        if pg is None:
            return dict(k=k, status='reparse_failed')
        res[name] = feats(pg, GM)
        if name == 'best':
            gc, pc = C.canonical(gg), C.canonical(pg)
            gn, pn = GM.extract_node_info(gc), GM.extract_node_info(pc)
            m, ug, up = GM.find_best_node_matches(gn, pn, 0.5)
            res['missed'] = [GM.normalize_label(gn[n]) for n in ug]
            res['spurious'] = [GM.normalize_label(pn[n]) for n in up]
            res['matched_pairs'] = [(GM.normalize_label(gn[a]), GM.normalize_label(pn[b[0]])) for a, b in m.items()][:40]
    return res


def main():
    src = json.loads((RUN / 'train_sources_private.json').read_text())
    ids = {s['id'] for s in src}
    dev = {r['id'] for r in json.loads((ROOT / 'research/results/primmorph_bestofn_dev40_20261205_v1/bundle/inputs.json').read_text())}
    hold = {r['id'] for r in json.loads((ROOT / 'research/results/primmorph_rsi_holdout100_20261206_v1/bundle/inputs.json').read_text())}
    assert not ids & dev and not ids & hold, (len(ids & dev), len(ids & hold))
    with ProcessPoolExecutor(8) as ex:
        rows = list(ex.map(one, range(len(src)), chunksize=8))
    ok = [r for r in rows if r['status'] == 'ok']
    keys = ok[0]['ref'].keys()
    agg = {w: {f: statistics.mean(r[w][f] for r in ok) for f in keys} for w in ('ref', 'best', 'worst')}
    ratio = {w: {f: statistics.median((r[w][f] + 1) / (r['ref'][f] + 1) for r in ok) for f in ('nodes', 'edges')} for w in ('best', 'worst')}
    missed, spurious = Counter(), Counter()
    for r in ok:
        missed.update(r['missed']); spurious.update(r['spurious'])
    words = lambda c: Counter(w for lab, n in c.items() for w in lab.split() for _ in range(n))  # noqa: E731
    out = dict(n_sources=len(src), status=Counter(r['status'] for r in rows), overlap_dev40=0, overlap_holdout100=0,
               mean_features=agg, median_count_ratio_vs_ref=ratio,
               best_edge_mean=statistics.mean(r['best_edge'] for r in ok), worst_edge_mean=statistics.mean(r['worst_edge'] for r in ok),
               top_missed_labels=missed.most_common(60), top_spurious_labels=spurious.most_common(60),
               top_missed_words=words(missed).most_common(60), top_spurious_words=words(spurious).most_common(60),
               examples=[dict(id=r['id'], missed=r['missed'][:12], spurious=r['spurious'][:12], matched=r['matched_pairs'][:12])
                         for r in ok[:40]])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'evidence.json').write_text(json.dumps(out, indent=1, default=list))
    print(json.dumps(dict(status=out['status'], mean_features=agg, ratio=ratio, best=out['best_edge_mean'], worst=out['worst_edge_mean']), default=list))


if __name__ == '__main__':
    main()
