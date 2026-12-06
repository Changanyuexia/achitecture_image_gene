"""v2 stage 1, round 1 data, version 2 (2026-12-06 evening). Same as build_v2s1_aligned_20261206 (v1 kept unchanged) plus:
  * relative-gain threshold: a source is eligible only if gain = best Edge F1 - median Edge F1 >= MIN_GAIN (.05);
  * targets wrapped in a ```dot fence like the r2 and gold targets (v1 wrote bare pygraphviz DOT: format shift vs r2);
  * readable-id pass (v2_readable_ids_20261206) on every target, exact-verified;
  * per-row gain/recall/bucket/difficulty kept in the outputs; hard_sources.json lists Hard / >20-node training-split
    sources of the pools (for the N=16 hard-source sampling of stage-1 round 2).
Original v1 description: reference-aligned rewrite (change A) + stratified, relative-gain selection
(change B) on the SAME existing pools that produced r2 (r0 pool 800, r2 pool 800, ext1200 pool), training split only.
Zero new sampling, so the comparison with r2 (plain ReST, 879 rows) and g879 (gold DOT, 879 matched sources) is at an
equal sampling budget.

Per source: candidates = parsable, EOS-complete samples of all pools. Best = max (Edge F1, Node F1, logprob_mean).
Eligibility: node recall of the best sample >= .5 (matched reference nodes / reference nodes; so the rewrite keeps a
real self-generated structure instead of replacing it) and gain = best Edge F1 - median Edge F1 of the source's
samples (relative gain; no fixed absolute threshold).
Stratified selection: buckets of reference node count (<=6, 7-12, 13-20, >20); quota per bucket proportional to the
bucket's share of ALL 2000 pool sources; within a bucket, highest gain first; total N = 879 (= r2 size).
Targets: rewrite(best, reference, mode) for mode in {full, labels}; both files written.
Outputs research/results/primmorph_v2s1_aligned_20261206_v1/bundle/{train_sft_full.json, train_sft_labels.json}, stats.json."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import v2_ref_aligned_rewrite_20261206 as RW  # noqa: E402
from research.diagnostics import v2_readable_ids_20261206 as RI  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
POOLS = [('r0', R / 'primmorph_selector_train_20261205_v1'), ('r2', R / 'primmorph_restem_r2pool_20261206_v1'),
         ('ext', R / 'primmorph_restem_ext1200_20261206_v1')]
OUT = R / 'primmorph_v2s1_aligned_20261206_v2/bundle'
N_TOTAL, MIN_RECALL, MIN_GAIN = 879, 0.5, 0.05


def bucket(n):
    return '<=6' if n <= 6 else '7-12' if n <= 12 else '13-20' if n <= 20 else '>20'


def main(limit=None):
    if (OUT / 'train_sft_full.json').exists():
        raise FileExistsError(OUT)
    per, refs = {}, {}
    for name, run in POOLS:
        src = json.loads((run / 'train_sources_private.json').read_text())
        for lab in (json.loads(x) for x in (run / 'labels.jsonl').read_text().splitlines()):
            s = src[lab['index']]
            refs[lab['id']] = s
            if lab['status'] != 'ok':
                continue
            rec = json.loads((run / f"remote_out/raw/{lab['index']:04d}.json").read_text())
            e = per.setdefault(lab['id'], [])
            for d, x in zip(rec['drafts'], lab['samples']):
                e.append(dict(pool=name, text=d['completion'], parsable=x['parsable'], eos=x['eos_complete'],
                              edge=x['edge_f1'], node=x['node_f1'], lp=x['logprob_mean'] or -1e9))
    ids = sorted(refs)[:limit] if limit else sorted(refs)
    cands, allb = [], {}
    for sid in ids:
        ref = normalize_dot(refs[sid]['dot'].strip().strip('"'))
        rg = C.parse(ref)
        if rg is None:
            continue
        b_ = bucket(rg.number_of_nodes()); allb[b_] = allb.get(b_, 0) + 1
        good = [c for c in per.get(sid, []) if c['parsable'] and c['eos']]
        if not good:
            continue
        best = max(good, key=lambda c: (c['edge'], c['node'], c['lp']))
        dot = M.dot_of(best['text'])
        full, st = RW.rewrite(dot, ref, 'full')
        if full is None:
            continue
        recall = st['matched'] / max(1, st['ref_nodes'])
        if recall < MIN_RECALL:
            continue
        labels, _ = RW.rewrite(dot, ref, 'labels')
        gain = best['edge'] - statistics.median(c['edge'] for c in per[sid])
        if gain < MIN_GAIN:
            continue
        cands.append(dict(source=sid, description=refs[sid]['description'], bucket=b_, gain=gain, recall=recall, best_edge=best['edge'],
                          pool=best['pool'], target_full=full, target_labels=labels, stats=st,
                          full_edge=C.score(ref, full)['strict']['edge_f1'], labels_edge=C.score(ref, labels)['strict']['edge_f1'] if labels else 0.0))
    tot = sum(allb.values())
    quota = {b: round(N_TOTAL * k / tot) for b, k in allb.items()}
    chosen = []
    for b, q in quota.items():
        pool = sorted([c for c in cands if c['bucket'] == b], key=lambda c: -c['gain'])
        chosen += pool[:q]
    short = N_TOTAL - len(chosen)
    if short > 0:  # fill from remaining candidates by gain, regardless of bucket
        rest = sorted([c for c in cands if c not in chosen], key=lambda c: -c['gain'])
        chosen += rest[:short]
    chosen = chosen[:N_TOTAL]
    OUT.mkdir(parents=True, exist_ok=True)
    for mode in ('full', 'labels'):
        rows = [dict(source=c['source'], description=c['description'], target=RI.rewrite_target('```dot\n' + c[f'target_{mode}'].rstrip() + '\n```')[0],
                     edge_f1=c[f'{mode}_edge'], pool=c['pool'], gain=c['gain'], recall=c['recall'], bucket=c['bucket'],
                     difficulty=refs[c['source']].get('difficulty')) for c in chosen if c[f'target_{mode}']]
        (OUT / f'train_sft_{mode}.json').write_text(json.dumps(rows, ensure_ascii=False))
    hard = sorted(sid for sid in ids if refs[sid].get('difficulty') == 'Hard' or (C.parse(normalize_dot(refs[sid]['dot'].strip().strip('"'))) or __import__('networkx').DiGraph()).number_of_nodes() > 20)
    (OUT / 'hard_sources.json').write_text(json.dumps([dict(id=sid, description=refs[sid]['description']) for sid in hard], ensure_ascii=False))
    stats = dict(min_gain=MIN_GAIN, sources=len(ids), eligible=len(cands), chosen=len(chosen), bucket_all=allb, quota=quota,
                 bucket_chosen={b: sum(c['bucket'] == b for c in chosen) for b in allb},
                 mean_best_edge=statistics.mean(c['best_edge'] for c in chosen), mean_full_edge=statistics.mean(c['full_edge'] for c in chosen),
                 mean_labels_edge=statistics.mean(c['labels_edge'] for c in chosen), mean_recall=statistics.mean(c['recall'] for c in chosen),
                 mean_gain=statistics.mean(c['gain'] for c in chosen),
                 difficulty={d: sum(refs[c['source']].get('difficulty') == d for c in chosen) for d in ('Easy', 'Medium', 'Hard')},
                 relabeled_per_target=statistics.mean(c['stats']['relabeled'] for c in chosen),
                 deleted_per_target=statistics.mean(c['stats']['deleted'] for c in chosen),
                 added_per_target=statistics.mean(c['stats']['added'] for c in chosen))
    (OUT / 'stats.json').write_text(json.dumps(stats, indent=1)); print(json.dumps(stats, indent=1))


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
