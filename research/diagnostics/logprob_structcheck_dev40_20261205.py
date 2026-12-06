"""CPU baseline (2026-12-05): log-prob selection after cheap structural checks, on the existing 320 Qwen3-8B samples.

Rules fixed before scoring:
  candidates = parsable samples (same decode as mbr_select_dev40_20261205)
  keep a candidate iff  (a) at least 2 nodes and 1 edge, (b) no isolated node (degree 0), (c) no self-loop
  pick = highest logprob_mean among kept (ties -> lower index); if none kept, fall back to logprob_mean over parsable
Compared with logprob_mean (no checks) by paired bootstrap (10,000 source resamples) on official Edge/Node F1 @ .5.
Scores of every sample are reused from selection_v1/rows.json (computed earlier with the same official metric).
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import equivalence_aware_reward_20261205 as R  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402


def keep(g):
    if g is None or len(g.labels) < 2 or not g.edges:
        return False
    if any(u == v for u, v in g.edges):
        return False
    touched = {x for e in g.edges for x in e}
    return all(v in touched for v in g.labels)


def main():
    out = M.RUN / 'selection_structcheck_v1'
    if out.exists():
        raise FileExistsError(out)
    rows = json.loads((M.RUN / 'selection_v1/rows.json').read_text())
    res = []
    for r in rows:
        s_rec = json.loads((M.RUN / 'remote_out/raw' / f"{r['index']:02d}_sample.json").read_text())
        samples = s_rec.get('drafts', [])
        dots = [M.dot_of(d['completion']) for d in samples]
        ok = [i for i, d in enumerate(dots) if d is not None]
        kept = [i for i in ok if keep(R.parse_dot(dots[i]))]
        pool = kept or ok
        pick = max(pool, key=lambda i: (samples[i]['logprob_mean'], -i)) if pool else None
        sc = r['sample_scores'][pick] if pick is not None else dict(node_f1=0.0, edge_f1=0.0)
        res.append(dict(index=r['index'], parsable=len(ok), kept=len(kept), fallback=not kept, pick=pick,
                        pick_logprob_mean=r['picks'].get('logprob_mean'), structcheck=sc, logprob_mean=r['logprob_mean'],
                        greedy=r['greedy'], random=r['random']))
    means = {s: {m: sum(x[s][m] for x in res) / len(res) for m in ('node_f1', 'edge_f1')}
             for s in ('structcheck', 'logprob_mean', 'greedy', 'random')}
    paired = {f'structcheck-{s}': {m: M.boot([x['structcheck'][m] - x[s][m] for x in res]) for m in ('edge_f1', 'node_f1')}
              for s in ('logprob_mean', 'greedy', 'random')}
    out.mkdir()
    summary = dict(n=len(res), means=means, paired=paired, kept_samples=sum(x['kept'] for x in res),
                   parsable_samples=sum(x['parsable'] for x in res), fallback_sources=sum(x['fallback'] for x in res),
                   same_pick_as_logprob=sum(x['pick'] == x['pick_logprob_mean'] for x in res))
    (out / 'rows.json').write_text(json.dumps(res, indent=1, default=float))
    (out / 'summary.json').write_text(json.dumps(summary, indent=1, default=float))
    print(json.dumps(summary, indent=1, default=float))


if __name__ == '__main__':
    main()
