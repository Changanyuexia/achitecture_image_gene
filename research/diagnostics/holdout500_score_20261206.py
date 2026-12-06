"""Holdout-500 = holdout100 + ext400 (2026-12-06). Primary metric fixed in build_holdout_ext400_20261206.py before any
ext400 output existed: canonical strict Edge F1 (tau .5, unparsable = 0), paired bootstrap (10k) and sign-flip
permutation test (10k) vs r0. Also parsable-only and format-failure rate.
Usage: holdout500_score_20261206.py NAME [NAME ...]  (first NAME is the base, normally r0)
Reads holdout100 outputs from primmorph_rsi_holdout100_20261206_v1/remote_out/<NAME> and ext400 outputs from
primmorph_rsi_holdout_ext400_20261206_v1/remote_out/<NAME>. Writes primmorph_rsi_holdout_ext400_20261206_v1/holdout500_v1.json."""
import json
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
PARTS = [(R / 'primmorph_rsi_holdout100_20261206_v1', 'remote_out'), (R / 'primmorph_rsi_holdout_ext400_20261206_v1', 'remote_out')]


def perm_p(d, n=10000, seed=20261206):
    rng = random.Random(seed); obs = abs(statistics.mean(d))
    return sum(abs(sum(x if rng.random() < .5 else -x for x in d)) / len(d) >= obs - 1e-12 for _ in range(n)) / n


def main(names):
    rows = {n: [] for n in names}
    meta = []
    for base, sub in PARTS:
        src = json.loads((base / 'holdout_private.json').read_text())
        for k, s in enumerate(src):
            g = normalize_dot(s['dot'].strip().strip('"'))
            meta.append(dict(part=base.name, k=k, difficulty=s.get('difficulty')))
            for n in names:
                p = base / sub / n / f'{k:03d}.json'
                rec = json.loads(p.read_text()) if p.exists() else None
                pred = M.dot_of(rec['completion']) if rec and rec.get('completion') else None
                rows[n].append(C.score(g, pred, 'canonical'))
    out = dict(n=len(meta), arms={}, vs_base={})
    for n in names:
        a = C.aggregate(rows[n], 'strict')
        out['arms'][n] = a
        print(f"{n:10s} edge {a['edge_f1']:.4f} node {a['node_f1']:.4f} fail {a['format_fail_rate']:.3f} parsable-edge {a['edge_f1_parsable_only']:.4f} n {a['n']}", flush=True)
    b = names[0]
    for n in names[1:]:
        d = [x['strict']['edge_f1'] - y['strict']['edge_f1'] for x, y in zip(rows[n], rows[b]) if x['status'] != 'gt_unparsable']
        bt = M.boot(d); bt['perm_p'] = perm_p(d)
        out['vs_base'][n] = bt
        print(f"{n} vs {b}: {bt['mean']:+.4f} [{bt['ci95'][0]:+.4f},{bt['ci95'][1]:+.4f}] W/L/T {bt['wins']}/{bt['losses']}/{bt['ties']} perm p {bt['perm_p']:.4f}", flush=True)
    (PARTS[1][0] / 'holdout500_v1.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
