"""Entity-first syntax repair + union-16 selection on dev40 (2026-12-05). CPU only.

Arms (all vs baseline pool logprob_mean pick, paired bootstrap over 40 sources):
  ef_fix_lp      : entity-first pool with dot_quote_repair applied to unparsable drafts (post-hoc, disclosed),
                   pick by own-prompt logprob_mean
  union_rescored : union of baseline 8 + repaired entity-first 8 parsable candidates; pick by logprob_mean of the
                   candidate re-scored under the BASELINE prompt (rescore job). Pre-declared before rescoring results.
  base_rescored  : control -- baseline pool only, picked by re-scored logprob (should equal the original pick)
  union_oracle   : headroom only
"""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import evaluate_text2arch_checkpoint_pilot as previous  # noqa: E402
from research.diagnostics.dot_quote_repair_20261205 import repair  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

E = ROOT / 'research/results/primmorph_entity_first_dev40_20261205_v1'
U = ROOT / 'research/results/primmorph_union_rescore_dev40_20261205_v1'
OUT = U / 'eval_v1'
Z = dict(node_f1=0.0, edge_f1=0.0)


def dot_fix(completion):
    d = M.dot_of(completion)
    if d is not None:
        return d, False
    try:
        raw = previous.decode_transport(completion)
    except ValueError:
        return None, False
    if not raw:
        return None, False
    r = repair(raw)
    return (r, True) if M.R.parse_dot(r) is not None else (None, False)


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    base = json.loads((M.RUN / 'selection_v1/rows.json').read_text())
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((M.RUN / 'bundle/inputs.json').read_text())
    resc = {r['index']: {(c['pool'], c['i']): c for c in r['cands']}
            for r in json.loads((U / 'remote_out/rescored.json').read_text())['rows']}
    rows, repaired = [], 0
    for k, inp in enumerate(inputs):
        gold = normalize_dot(sources[inp['id']]['raw']['Dot code'].strip().strip('"'))
        ed = json.loads((E / f'remote_out/raw/{k:02d}.json').read_text())['drafts']
        fixed = [dot_fix(d['completion']) for d in ed]
        repaired += sum(f[1] for f in fixed)
        esc = [M.score(gold, d) for d, _ in fixed]
        eok = [i for i, (d, _) in enumerate(fixed) if d is not None]
        bsc = base[k]['sample_scores']
        bok = [i for i in range(len(bsc)) if M.dot_of(json.loads((M.RUN / f'remote_out/raw/{k:02d}_sample.json').read_text())['drafts'][i]['completion'])]
        r = dict(index=k, id=inp['id'], baseline_lp=base[k]['logprob_mean'], ef_parsable=len(eok))
        r['ef_fix_lp'] = dict(esc[max(eok, key=lambda i: (ed[i]['logprob_mean'], -i))]) if eok else dict(Z)
        cand = [('base', i, bsc[i]) for i in bok] + [('ef', i, esc[i]) for i in eok]
        key = lambda c: (resc[k][(c[0], c[1])]['lp_mean'] if resc[k][(c[0], c[1])]['lp_mean'] is not None else -1e9)  # noqa: E731
        bu = max(cand, key=lambda c: (key(c), c[0] == 'base', -c[1]))
        r['union_rescored'] = dict(bu[2], pool=bu[0], i=bu[1])
        bb = max([c for c in cand if c[0] == 'base'], key=lambda c: (key(c), -c[1]))
        r['base_rescored'] = dict(bb[2], i=bb[1], same_as_original=bb[1] == base[k]['picks']['logprob_mean'])
        r['union_oracle'] = max((c[2] for c in cand), key=lambda s: (s['edge_f1'], s['node_f1']))
        rows.append(r)
    arms = ('baseline_lp', 'ef_fix_lp', 'union_rescored', 'base_rescored', 'union_oracle')
    means = {a: {m: statistics.mean(r[a][m] for r in rows) for m in Z} for a in arms}
    paired = {a: {m: M.boot([r[a][m] - r['baseline_lp'][m] for r in rows]) for m in Z} for a in arms if a != 'baseline_lp'}
    OUT.mkdir()
    summ = dict(n=len(rows), means=means, paired_vs_baseline_lp=paired, ef_repaired=repaired,
                ef_parsable=sum(r['ef_parsable'] for r in rows),
                union_picked_ef=sum(r['union_rescored']['pool'] == 'ef' for r in rows),
                base_rescored_same=sum(r['base_rescored']['same_as_original'] for r in rows))
    (OUT / 'rows.json').write_text(json.dumps(rows, indent=1, default=float))
    (OUT / 'summary.json').write_text(json.dumps(summ, indent=1, default=float))
    f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
    print({k: v for k, v in summ.items() if k not in ('means', 'paired_vs_baseline_lp')})
    for a in arms:
        p = paired.get(a)
        print(a, '%.3f %.3f' % (means[a]['node_f1'], means[a]['edge_f1']), f(p['node_f1']) if p else '', '|', f(p['edge_f1']) if p else '')


if __name__ == '__main__':
    main()
