"""Score greedy outputs on the 100-source training-split selection set (2026-12-06). Usage: score_holdout_20261206.py
NAME [NAME ...]; reads research/results/primmorph_rsi_holdout100_20261206_v1/remote_out/<NAME>/{k:03d}.json.
Official metric @.5 vs the training reference. Prints means and paired bootstrap of each NAME vs the first NAME.
This set (not dev40) decides acceptance of RSI rounds."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

H = ROOT / 'research/results/primmorph_rsi_holdout100_20261206_v1'


def main(names):
    src = json.loads((H / 'holdout_private.json').read_text())
    res = {}
    for n in names:
        sc = []
        for k, s in enumerate(src):
            p = H / 'remote_out' / n / f'{k:03d}.json'
            rec = json.loads(p.read_text()) if p.exists() else None
            gold = normalize_dot(s['dot'].strip().strip('"'))
            sc.append(M.score(gold, M.dot_of(rec['completion'])) if rec else dict(node_f1=0.0, edge_f1=0.0))
        res[n] = sc
        (H / 'remote_out' / n / 'scores.json').write_text(json.dumps(dict(
            means={m: statistics.mean(x[m] for x in sc) for m in ('node_f1', 'edge_f1')}, scores=sc), indent=1))
    f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
    for n in names:
        m = {k: statistics.mean(x[k] for x in res[n]) for k in ('node_f1', 'edge_f1')}
        line = f"{n} node {m['node_f1']:.3f} edge {m['edge_f1']:.3f}"
        if n != names[0]:
            line += ' | vs ' + names[0] + ' edge ' + f(M.boot([a['edge_f1'] - b['edge_f1'] for a, b in zip(res[n], res[names[0]])]))
        print(line)


if __name__ == '__main__':
    main(sys.argv[1:])
