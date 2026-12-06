"""Score the anti-repetition decoding check (2026-12-06): dev40 first 20 items, r0 and g2000, configs plain / rp1.05 /
rp1.10 / nrng24, canonical strict (tau .5, unparsable 0) raw and after the uniform post-processing, token-cap hits.
Writes research/results/primmorph_v2s1_decode_guard_20261206_v1/scores_v1.json."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import decode_postprocess_20261206 as P  # noqa: E402
from research.diagnostics import score_zeroshot_api_20261206 as Z  # noqa: E402

D = ROOT / 'research/results/primmorph_v2s1_decode_guard_20261206_v1'


def main():
    golds = Z.golds('dev40')[:20]
    res = {}
    for arm in ('r0', 'g2000'):
        base = None
        for cfg in ('plain', 'rp1.05', 'rp1.10', 'nrng24'):
            raw, post, cap = [], [], 0
            for k, g in enumerate(golds):
                rec = json.loads((D / 'remote_out' / arm / cfg / f'{k:03d}.json').read_text())
                comp = rec['completion']; cap += not rec['eos_complete']
                a = P.C.score(g, P.dot_of(comp), 'canonical')
                sd, _ = P.salvage(comp); sd = P.dot_of('```dot\n' + sd + '\n```') if sd else None
                b = P.C.score(g, sd, 'canonical') if sd else a
                raw.append(a); post.append(b if (b['status'] == 'ok' or a['status'] != 'ok') else a)
            ra, pa = P.C.aggregate(raw, 'strict'), P.C.aggregate(post, 'strict')
            v = dict(raw_edge=ra['edge_f1'], raw_fail=ra['format_fail_rate'], post_edge=pa['edge_f1'], post_node=pa['node_f1'], no_eos=cap)
            if base is None:
                base = post
            else:
                bt = P.M.boot([x['strict']['edge_f1'] - y['strict']['edge_f1'] for x, y in zip(post, base)])
                v['post_edge_vs_plain'] = [bt['mean'], *bt['ci95']]; v['wlt'] = [bt['wins'], bt['losses'], bt['ties']]
            res[f'{arm}/{cfg}'] = v
            d = v.get('post_edge_vs_plain')
            print(f"| {arm} | {cfg} | {v['raw_edge']:.3f} | {v['raw_fail']:.0%} | {v['post_edge']:.3f} | {v['post_node']:.3f} | {cap}/20 | "
                  + (f"{d[0]:+.3f} [{d[1]:+.3f},{d[2]:+.3f}] W/L/T {v['wlt']}" if d else '—') + ' |')
    (D / 'scores_v1.json').write_text(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
