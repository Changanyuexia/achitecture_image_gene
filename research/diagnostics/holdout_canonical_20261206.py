"""Canonical (node-order-invariant) rescoring of the holdout-100 greedy arms, 2026-12-06.
Usage: holdout_canonical_20261206.py BASE NAME [NAME ...]
Reads research/results/primmorph_rsi_holdout100_20261206_v1/remote_out/<NAME>/{k:03d}.json, scores with
edge_f1_canonical_20261206 (raw / canonical, strict and official scorers, format gate = unparsable scores 0),
paired bootstrap vs BASE, and an invariance check (20 random declaration orders) on the first 20 parsable items
of each arm. Writes remote_out/canonical_v1.json. CPU only, no model/API calls."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

H = ROOT / 'research/results/primmorph_rsi_holdout100_20261206_v1'


def main(names):
    src = json.loads((H / 'holdout_private.json').read_text())
    golds = [normalize_dot(s['dot'].strip().strip('"')) for s in src]
    out = dict(n=len(src), arms={})
    rows = {}
    for n in names:
        rs, inv = [], []
        for k, g in enumerate(golds):
            p = H / 'remote_out' / n / f'{k:03d}.json'
            pred = M.dot_of(json.loads(p.read_text())['completion']) if p.exists() else None
            r = dict(raw=C.score(g, pred, 'raw'), canonical=C.score(g, pred, 'canonical'))
            rs.append(r)
            if r['canonical']['status'] == 'ok' and len(inv) < 20:
                inv.append(C.invariance_check(g, pred, k=20))
        rows[n] = rs
        arm = {}
        for mode in ('raw', 'canonical'):
            for sc in ('strict', 'official'):
                arm[f'{mode}/{sc}'] = C.aggregate([r[mode] for r in rs], sc)
        arm['invariance'] = dict(items=len(inv), canonical_distinct_max=max(a for a, _ in inv),
                                 raw_items_order_sensitive=sum(b > 1 for _, b in inv))
        out['arms'][n] = arm
        print(n, json.dumps({k: (round(v['edge_f1'], 4), round(v['node_f1'], 4)) for k, v in arm.items() if '/' in k}),
              'fail', round(arm['canonical/strict']['format_fail_rate'], 3), 'inv', arm['invariance'], flush=True)
    base = names[0]
    out['vs_base'] = {}
    for n in names[1:]:
        d = {}
        for mode in ('raw', 'canonical'):
            for sc in ('strict', 'official'):
                diffs = [a[mode][sc]['edge_f1'] - b[mode][sc]['edge_f1'] for a, b in zip(rows[n], rows[base])
                         if a[mode]['status'] != 'gt_unparsable']
                d[f'{mode}/{sc}'] = M.boot(diffs)
        out['vs_base'][n] = d
        print(n, 'vs', base, json.dumps({k: [round(v['mean'], 4), [round(x, 4) for x in v['ci95']]] for k, v in d.items()}), flush=True)
    (H / 'remote_out' / 'canonical_v1.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
