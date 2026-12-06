"""Evaluate the zero-training AnyJev-style Score selector on dev40 (2026-12-05). Rules fixed before results:
expected score E = sum_s s * p(s) over 1..9 (p renormalised over the 9 labels).
  jev_raw_{pool}   : argmax E under raw label probabilities
  jev_cal_{pool}   : argmax E under prior-corrected probabilities (log p - log p_null, renormalised)
  jev_cal_lp_{pool}: argmax z(E_cal) + 1.0 * z(logprob_mean re-scored under the baseline prompt) (fixed weight)
pool in {base8, union16}. Ties -> base pool, lower index. Paired bootstrap vs baseline logprob_mean pick."""
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import dev40_error_and_fusion_20261205 as D  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

J = ROOT / 'research/results/primmorph_jev_score_dev40_20261205_v1'
U = ROOT / 'research/results/primmorph_union_rescore_dev40_20261205_v1'
Z = dict(node_f1=0.0, edge_f1=0.0)


def expect(lp):
    m = max(lp); p = [math.exp(x - m) for x in lp]; s = sum(p)
    return sum((i + 1) * q / s for i, q in enumerate(p))


def main():
    out = J / 'eval_v1'
    if out.exists():
        raise FileExistsError(out)
    base = json.loads((M.RUN / 'selection_v1/rows.json').read_text())
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inp = {r['index']: r for r in json.loads((J / 'bundle/inputs.json').read_text())}
    jev = {r['index']: r for r in json.loads((J / 'remote_out/jev_scores.json').read_text())['rows']}
    resc = {r['index']: {(c['pool'], c['i']): c['lp_mean'] for c in r['cands']}
            for r in json.loads((U / 'remote_out/rescored.json').read_text())['rows']}
    rows = []
    for k in range(40):
        gold = normalize_dot(sources[inp[k]['id']]['raw']['Dot code'].strip().strip('"'))
        cands = inp[k]['cands']; js = jev[k]['cands']; null = jev[k]['null']
        assert [(c['pool'], c['i']) for c in cands] == [(c['pool'], c['i']) for c in js]
        sc = [M.score(gold, c['dot']) for c in cands]
        er = [expect(c['logp']) for c in js]
        ec = [expect([a - b for a, b in zip(c['logp'], null)]) for c in js]
        lp = [resc[k][(c['pool'], c['i'])] for c in cands]
        r = dict(index=k, baseline_lp=base[k]['logprob_mean'])
        for pool, keep in (('base8', lambda c: c['pool'] == 'base'), ('union16', lambda c: True)):
            idx = [i for i, c in enumerate(cands) if keep(c)]
            if not idx:
                for a in ('jev_raw', 'jev_cal', 'jev_cal_lp', 'oracle'):
                    r[f'{a}_{pool}'] = dict(Z)
                continue
            tie = lambda i: (cands[i]['pool'] == 'base', -cands[i]['i'])  # noqa: E731
            zc, zl = D.zs([ec[i] for i in idx]), D.zs([lp[i] for i in idx])
            comb = {i: zc[j] + zl[j] for j, i in enumerate(idx)}
            for a, f in (('jev_raw', lambda i: er[i]), ('jev_cal', lambda i: ec[i]), ('jev_cal_lp', lambda i: comb[i])):
                p = max(idx, key=lambda i: (f(i), *tie(i)))
                r[f'{a}_{pool}'] = dict(sc[p], pool=cands[p]['pool'], i=cands[p]['i'])
            r[f'oracle_{pool}'] = max((sc[i] for i in idx), key=lambda q: (q['edge_f1'], q['node_f1']))
        rows.append(r)
    arms = ['baseline_lp'] + [f'{a}_{p}' for p in ('base8', 'union16') for a in ('jev_raw', 'jev_cal', 'jev_cal_lp', 'oracle')]
    means = {a: {m: statistics.mean(r[a][m] for r in rows) for m in Z} for a in arms}
    paired = {a: {m: M.boot([r[a][m] - r['baseline_lp'][m] for r in rows]) for m in Z} for a in arms[1:]}
    out.mkdir()
    (out / 'rows.json').write_text(json.dumps(rows, indent=1, default=float))
    (out / 'summary.json').write_text(json.dumps(dict(n=40, means=means, paired=paired,
                                                      union_picked_ef={a: sum(r[a].get('pool') == 'ef' for r in rows) for a in arms if 'union16' in a and 'oracle' not in a}),
                                                 indent=1, default=float))
    f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
    for a in arms:
        p = paired.get(a)
        print(a, '%.3f %.3f' % (means[a]['node_f1'], means[a]['edge_f1']), f(p['node_f1']) if p else '', '|', f(p['edge_f1']) if p else '')


if __name__ == '__main__':
    main()
