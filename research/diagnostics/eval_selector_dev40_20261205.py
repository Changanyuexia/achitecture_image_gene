"""Score the trained pairwise selector's frozen dev40 picks (2026-12-05) vs the baseline logprob_mean pick.
Arms: selector_interp (alpha chosen on the training val split), selector_only. Paired bootstrap over 40 sources."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402

S = ROOT / 'research/results/primmorph_selector_train_20261205_v1'
Z = dict(node_f1=0.0, edge_f1=0.0)


def main():
    out = S / 'eval_v1'
    if out.exists():
        raise FileExistsError(out)
    res = json.loads((S / 'remote_out/selector_result.json').read_text())
    base = json.loads((M.RUN / 'selection_v1/rows.json').read_text())
    rows = []
    for k, b in enumerate(base):
        d = res['dev'].get(str(k))
        r = dict(index=k, baseline_lp=b['logprob_mean'])
        for a in ('pick_interp', 'pick_selector_only'):
            r[a] = dict(b['sample_scores'][d[a]], pick=d[a]) if d else dict(Z)
        rows.append(r)
    arms = ('baseline_lp', 'pick_interp', 'pick_selector_only')
    means = {a: {m: statistics.mean(r[a][m] for r in rows) for m in Z} for a in arms}
    paired = {a: {m: M.boot([r[a][m] - r['baseline_lp'][m] for r in rows]) for m in Z} for a in arms[1:]}
    out.mkdir()
    (out / 'summary.json').write_text(json.dumps(dict(alpha=res['alpha'], val_table=res['val_table'], n_train=res['n_train'],
                                                      n_val=res['n_val'], means=means, paired=paired), indent=1, default=float))
    (out / 'rows.json').write_text(json.dumps(rows, indent=1, default=float))
    f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
    print('alpha', res['alpha'], res['val_table'])
    for a in arms:
        p = paired.get(a)
        print(a, '%.3f %.3f' % (means[a]['node_f1'], means[a]['edge_f1']), f(p['node_f1']) if p else '', '|', f(p['edge_f1']) if p else '')


if __name__ == '__main__':
    main()
