"""Evaluate method A v2 (same rules as v1 eval) (entity-first two-stage generation) on dev40 (2026-12-05). CPU only.

Pre-declared primary: Edge F1 of ef_logprob_mean (parsable stage-2 sample with highest logprob_mean; none parsable ->
0) minus the baseline pool's logprob_mean pick, paired bootstrap over 40 sources. Also Node F1, random/oracle of the
new pool, and the label normalisation L4 (first line + strip parentheses + description grounding) on ef pick.
"""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import dev40_error_and_fusion_20261205 as D  # noqa: E402
from research.diagnostics import dev40_gap_targeted_20261205 as G  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

RUN = ROOT / 'research/results/primmorph_entity_first_v2_dev40_20261205_v1'
OUT = RUN / 'eval_v1'
Z = dict(node_f1=0.0, edge_f1=0.0)


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    base = json.loads((M.RUN / 'selection_v1/rows.json').read_text())
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((RUN / 'bundle/inputs.json').read_text())
    rows, status = [], {}
    for k, inp in enumerate(inputs):
        gold = normalize_dot(sources[inp['id']]['raw']['Dot code'].strip().strip('"'))
        p = RUN / f'remote_out/raw/{k:02d}.json'
        rec = json.loads(p.read_text()) if p.exists() else dict(status='missing')
        status[rec['status']] = status.get(rec['status'], 0) + 1
        drafts = rec.get('drafts', []) if rec['status'] == 'ok' else []
        dots = [M.dot_of(d['completion']) for d in drafts]
        sc = [M.score(gold, d) for d in dots]
        ok = [i for i, d in enumerate(dots) if d is not None]
        r = dict(index=k, id=inp['id'], status=rec['status'], n_parsable=len(ok), baseline_lp=base[k]['logprob_mean'],
                 baseline_oracle=base[k]['oracle'], sample_scores=sc,
                 eos=sum(d['eos_complete'] for d in drafts), tokens=[d['tokens'] for d in drafts])
        if ok:
            pick = max(ok, key=lambda i: (drafts[i]['logprob_mean'], -i))
            r['ef_logprob_mean'] = dict(sc[pick], pick=pick)
            r['ef_random'] = {m: statistics.mean(sc[i][m] for i in ok) for m in Z}
            r['ef_oracle'] = max((sc[i] for i in ok), key=lambda s: (s['edge_f1'], s['node_f1']))
            g = D.graph(dots[pick]); gr = G.grounder(inp['description'])
            r['ef_lp_L4'] = M.score(gold, G.emit_graph(G.relabel(g, lambda l: gr(G.strip_paren(G.first_line(l)))))) if g else Z
        else:
            for a in ('ef_logprob_mean', 'ef_random', 'ef_oracle', 'ef_lp_L4'):
                r[a] = dict(Z)
        rows.append(r)
        print(json.dumps(dict(k=k, status=rec['status'], ok=len(ok), base=round(r['baseline_lp']['edge_f1'], 3),
                              ef=round(r['ef_logprob_mean']['edge_f1'], 3))), flush=True)
    arms = ('baseline_lp', 'ef_logprob_mean', 'ef_lp_L4', 'ef_random', 'ef_oracle', 'baseline_oracle')
    means = {a: {m: statistics.mean(r[a][m] for r in rows) for m in Z} for a in arms}
    paired = {a: {m: M.boot([r[a][m] - r['baseline_lp'][m] for r in rows]) for m in Z} for a in arms if a != 'baseline_lp'}
    OUT.mkdir()
    (OUT / 'rows.json').write_text(json.dumps(rows, indent=1, default=float))
    (OUT / 'summary.json').write_text(json.dumps(dict(n=len(rows), status=status, means=means, paired_vs_baseline_lp=paired,
                                                      parsable=sum(r['n_parsable'] for r in rows), eos=sum(r['eos'] for r in rows)),
                                                 indent=1, default=float))
    f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
    print(status)
    for a in arms:
        p = paired.get(a)
        print(a, '%.3f %.3f' % (means[a]['node_f1'], means[a]['edge_f1']), f(p['node_f1']) if p else '', '|', f(p['edge_f1']) if p else '')


if __name__ == '__main__':
    main()
