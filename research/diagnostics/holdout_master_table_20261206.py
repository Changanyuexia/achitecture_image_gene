"""Master holdout-100 table (2026-12-06): every arm (own Qwen3-8B rounds, gold-SFT ladder, Text2Arch checkpoint, API
zero-shot) scored four ways: canonical strict zero-on-error (PRIMARY), canonical strict parsable-only, official README
scorer (text_metrics.py, raw declaration order, failures skipped = official default) and the same official scorer
zero-on-error. Paired bootstrap of the primary vs Qwen3-8B r0. CPU only.
Writes research/results/primmorph_rsi_holdout100_20261206_v1/master_table_v1.json and prints a markdown table."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import official_text2arch_eval_20261206 as O  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
H = R / 'primmorph_rsi_holdout100_20261206_v1'
API = R / 'primmorph_zeroshot_api_20261206_v1/holdout100'


def main():
    src = json.loads((H / 'holdout_private.json').read_text())
    golds = [normalize_dot(s['dot'].strip().strip('"')) for s in src]
    arms = {f'qwen3-8b/{n}': H / 'remote_out' / n for n in ('r0', 'r1', 'r2', 'dpo', 'g208', 'g879', 'g2000', 't2a_ckpt')}
    arms.update({p.name: p for p in sorted(API.iterdir()) if p.is_dir()})
    out, prim = {}, {}
    for name, d in arms.items():
        cr, orow, written = [], [], 0
        for k, g in enumerate(golds):
            p = d / f'{k:03d}.json'
            rec = json.loads(p.read_text()) if p.exists() else None
            written += rec is not None
            pred = M.dot_of(rec['completion']) if rec and rec.get('completion') else None
            cr.append(C.score(g, pred, 'canonical'))
            orow.append(O.item(g, normalize_dot(pred) if pred else None))
        ca = C.aggregate(cr, 'strict'); oa = O.aggregate(orow)
        prim[name] = cr
        out[name] = dict(written=written, primary_edge=ca['edge_f1'], primary_node=ca['node_f1'], fail=ca['format_fail_rate'],
                         parsable_edge=ca['edge_f1_parsable_only'], parsable_node=ca['node_f1_parsable_only'],
                         official_skip_edge=(oa['skip_failures_official_default'] or {}).get('edge_f1'),
                         official_skip_node=(oa['skip_failures_official_default'] or {}).get('node_f1'),
                         official_zero_edge=oa['zero_on_error']['edge_f1'])
    base = prim['qwen3-8b/r0']
    for name, rows in prim.items():
        if name != 'qwen3-8b/r0':
            b = M.boot([a['strict']['edge_f1'] - c['strict']['edge_f1'] for a, c in zip(rows, base) if a['status'] != 'gt_unparsable'])
            out[name]['vs_r0'] = [b['mean'], *b['ci95']]
    (H / 'master_table_v1.json').write_text(json.dumps(out, indent=1))
    print('| arm | written | Edge (primary) | Node | fail | Edge parsable-only | official README Edge (skip fail) | official Node | Δ vs r0 [95% CI] |')
    print('|---|---|---|---|---|---|---|---|---|')
    f = lambda x: '—' if x is None else f'{x:.3f}'  # noqa: E731
    for name, v in out.items():
        d = v.get('vs_r0')
        print(f"| {name} | {v['written']} | {f(v['primary_edge'])} | {f(v['primary_node'])} | {v['fail']:.0%} | {f(v['parsable_edge'])} | "
              f"{f(v['official_skip_edge'])} | {f(v['official_skip_node'])} | " + (f'{d[0]:+.3f} [{d[1]:+.3f},{d[2]:+.3f}]' if d else '—') + ' |')


if __name__ == '__main__':
    main()
