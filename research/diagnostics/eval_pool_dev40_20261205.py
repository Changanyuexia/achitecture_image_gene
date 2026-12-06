"""Generic dev40 evaluation of a best-of-N pool directory with {k:02d}_greedy.json / {k:02d}_sample.json records
(2026-12-05). Arms: greedy, logprob_mean pick, random (expected), oracle. Paired bootstrap vs the Qwen3-8B baseline
pool's logprob_mean pick and vs its greedy. Usage: eval_pool_dev40_20261205.py <raw_dir> <out_dir> [--official-dot]
(--official-dot: score the official extract_dot_code output instead of the shared transport decoder)."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

Z = dict(node_f1=0.0, edge_f1=0.0)


def main(raw, out, official):
    if out.exists():
        raise FileExistsError(out)
    base = json.loads((M.RUN / 'selection_v1/rows.json').read_text())
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((M.RUN / 'bundle/inputs.json').read_text())
    rows, status = [], {}

    def dot(d):
        if official:
            x = d.get('official_dot') or ''
            return x if x and M.R.parse_dot(x) is not None else None
        return M.dot_of(d['completion'])
    for k, inp in enumerate(inputs):
        gold = normalize_dot(sources[inp['id']]['raw']['Dot code'].strip().strip('"'))
        g = json.loads((raw / f'{k:02d}_greedy.json').read_text()) if (raw / f'{k:02d}_greedy.json').exists() else dict(status='missing')
        s = json.loads((raw / f'{k:02d}_sample.json').read_text()) if (raw / f'{k:02d}_sample.json').exists() else dict(status='missing')
        for x in (g, s):
            status[x['status']] = status.get(x['status'], 0) + 1
        gd = g.get('drafts', [None])[0] if g['status'] == 'ok' else None
        drafts = s.get('drafts', []) if s['status'] == 'ok' else []
        dots = [dot(d) for d in drafts]
        sc = [M.score(gold, d) for d in dots]
        ok = [i for i, d in enumerate(dots) if d is not None]
        r = dict(index=k, id=inp['id'], greedy=M.score(gold, dot(gd)) if gd else dict(Z), n_parsable=len(ok),
                 base_lp=base[k]['logprob_mean'], base_greedy=base[k]['greedy'], sample_scores=sc)
        if ok:
            p = max(ok, key=lambda i: (drafts[i]['logprob_mean'], -i))
            r['logprob_mean'] = dict(sc[p], pick=p)
            r['random'] = {m: statistics.mean(sc[i][m] for i in ok) for m in Z}
            r['oracle'] = max((sc[i] for i in ok), key=lambda q: (q['edge_f1'], q['node_f1']))
        else:
            r.update(logprob_mean=dict(Z), random=dict(Z), oracle=dict(Z))
        rows.append(r)
    arms = ('greedy', 'logprob_mean', 'random', 'oracle', 'base_greedy', 'base_lp')
    means = {a: {m: statistics.mean(r[a][m] for r in rows) for m in Z} for a in arms}
    paired = {f'{a}-{b}': {m: M.boot([r[a][m] - r[b][m] for r in rows]) for m in Z}
              for a in ('greedy', 'logprob_mean', 'oracle') for b in ('base_lp', 'base_greedy')}
    out.mkdir(parents=True)
    (out / 'rows.json').write_text(json.dumps(rows, indent=1, default=float))
    (out / 'summary.json').write_text(json.dumps(dict(n=len(rows), status=status, parsable=sum(r['n_parsable'] for r in rows),
                                                      means=means, paired=paired, official_dot=official), indent=1, default=float))
    f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
    print(status, 'parsable', sum(r['n_parsable'] for r in rows))
    for a in arms:
        print(a, '%.3f %.3f' % (means[a]['node_f1'], means[a]['edge_f1']))
    for k, v in paired.items():
        print(k, 'node', f(v['node_f1']), '| edge', f(v['edge_f1']))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]), '--official-dot' in sys.argv)
