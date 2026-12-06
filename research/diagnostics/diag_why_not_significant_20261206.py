"""Why is r2 not significantly better than r0 on holdout-100? (2026-12-06). CPU only, existing outputs, canonical
strict scoring (edge_f1_canonical_20261206, tau .5). Sections: power, per-item strata, error decomposition (categories
of dev40_error_and_fusion_20261205 applied to canonically ordered graphs), training-data audit (879 r2 SFT targets).
Writes research/results/primmorph_rsi_holdout100_20261206_v1/diag_why_v1.json."""
from collections import Counter, defaultdict
import difflib
import json
import math
from pathlib import Path
import random
import re
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import dev40_error_and_fusion_20261205 as E  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
H = R / 'primmorph_rsi_holdout100_20261206_v1'
GM = C.GM
nl = GM.normalize_label


def g2d(g):
    if g is None:
        return None
    g = C.canonical(g)
    return dict(nodes=GM.extract_node_info(g), edges=GM.extract_edge_info(g))


def labels(g):
    return [nl(str(g.nodes[n].get('label', n)).strip('"')) for n in g.nodes()]


def literal_frac(labs, desc):
    d = nl(desc)
    return sum(1 for l in labs if l and l in d) / len(labs) if labs else 0.0


def load_arm(name, golds):
    out = []
    for k in range(len(golds)):
        p = H / 'remote_out' / name / f'{k:03d}.json'
        rec = json.loads(p.read_text()) if p.exists() else dict(completion='', eos_complete=False)
        dot = M.dot_of(rec['completion'])
        out.append(dict(dot=dot, eos=rec.get('eos_complete', False), g=C.parse(dot) if dot else None))
    return out


def main():
    src = json.loads((H / 'holdout_private.json').read_text())
    gold_dots = [normalize_dot(s['dot'].strip().strip('"')) for s in src]
    golds = [C.parse(d) for d in gold_dots]
    arms = {n: load_arm(n, gold_dots) for n in ('r0', 'r1', 'r2')}
    sc = {n: [C.score(gd, a['dot'], 'canonical')['strict'] if C.parse(gd) is not None else None for gd, a in zip(gold_dots, arms[n])]
          for n in arms}
    idx = [k for k in range(len(src)) if sc['r0'][k] is not None]
    d = [sc['r2'][k]['edge_f1'] - sc['r0'][k]['edge_f1'] for k in idx]
    n = len(d); mu = statistics.mean(d); sd = statistics.stdev(d)
    z = 1.959964 + 0.841621
    power = dict(n=n, mean_diff=mu, sd_diff=sd, se=sd / math.sqrt(n), mde_80=z * sd / math.sqrt(n),
                 n_needed_for_observed=math.ceil((z * sd / mu) ** 2) if mu > 0 else None,
                 n_needed_for_005=math.ceil((z * sd / 0.05) ** 2),
                 frac_ties=sum(abs(x) < 1e-9 for x in d) / n,
                 r0_sd=statistics.stdev(sc['r0'][k]['edge_f1'] for k in idx), corr_r0_r2=statistics.correlation(
                     [sc['r0'][k]['edge_f1'] for k in idx], [sc['r2'][k]['edge_f1'] for k in idx]))
    # sign-flip permutation p
    rng = random.Random(0); obs = abs(mu)
    power['perm_p_two_sided'] = sum(abs(statistics.mean(x * rng.choice((-1, 1)) for x in d)) >= obs - 1e-12 for _ in range(5000)) / 5000

    # strata
    rows = []
    for k in idx:
        g = golds[k]
        rows.append(dict(k=k, diff=sc['r2'][k]['edge_f1'] - sc['r0'][k]['edge_f1'], r0=sc['r0'][k]['edge_f1'], r2=sc['r2'][k]['edge_f1'],
                         nodes=g.number_of_nodes(), edges=g.number_of_edges(), difficulty=src[k]['difficulty'],
                         r0_ok=arms['r0'][k]['g'] is not None, r2_ok=arms['r2'][k]['g'] is not None,
                         r0_nodes=arms['r0'][k]['g'].number_of_nodes() if arms['r0'][k]['g'] is not None else 0,
                         r2_nodes=arms['r2'][k]['g'].number_of_nodes() if arms['r2'][k]['g'] is not None else 0,
                         r0_lit=literal_frac(labels(arms['r0'][k]['g']), src[k]['description']) if arms['r0'][k]['g'] is not None else None,
                         r2_lit=literal_frac(labels(arms['r2'][k]['g']), src[k]['description']) if arms['r2'][k]['g'] is not None else None,
                         ref_lit=literal_frac(labels(g), src[k]['description'])))

    def grp(key):
        b = defaultdict(list)
        for r in rows:
            b[key(r)].append(r['diff'])
        return {str(kk): dict(n=len(v), mean=statistics.mean(v), wins=sum(x > 1e-9 for x in v), losses=sum(x < -1e-9 for x in v))
                for kk, v in sorted(b.items())}
    nb = lambda x: '<=6' if x <= 6 else '7-12' if x <= 12 else '13-20' if x <= 20 else '>20'  # noqa: E731
    strata = dict(by_ref_nodes=grp(lambda r: nb(r['nodes'])), by_ref_edges=grp(lambda r: nb(r['edges'])),
                  by_difficulty=grp(lambda r: r['difficulty']), by_r0_score=grp(lambda r: 'r0=0' if r['r0'] == 0 else 'r0<.5' if r['r0'] < .5 else 'r0>=.5'))
    fmt = Counter((r['r0_ok'], r['r2_ok']) for r in rows)
    fmt_effect = dict(both_ok=fmt[(True, True)], r0_fail_only=fmt[(False, True)], r2_fail_only=fmt[(True, False)], both_fail=fmt[(False, False)],
                      diff_from_r0_fail_only=sum(r['diff'] for r in rows if not r['r0_ok'] and r['r2_ok']) / n,
                      diff_from_r2_fail_only=sum(r['diff'] for r in rows if r['r0_ok'] and not r['r2_ok']) / n,
                      diff_both_ok_mean=statistics.mean(r['diff'] for r in rows if r['r0_ok'] and r['r2_ok']))
    big = sorted(rows, key=lambda r: r['diff'])
    sizes = {a: dict(mean_nodes=statistics.mean(r[a + '_nodes'] for r in rows if r[a + '_ok']),
                     median_ratio_vs_ref=statistics.median(r[a + '_nodes'] / max(r['nodes'], 1) for r in rows if r[a + '_ok']),
                     mean_literal_label_frac=statistics.mean(r[a + '_lit'] for r in rows if r[a + '_lit'] is not None)) for a in ('r0', 'r2')}
    sizes['ref'] = dict(mean_nodes=statistics.mean(r['nodes'] for r in rows), mean_literal_label_frac=statistics.mean(r['ref_lit'] for r in rows))

    # error decomposition on canonical graphs
    err = {}
    for a in ('r0', 'r1', 'r2'):
        c = Counter()
        for k in idx:
            c += E.decompose(g2d(golds[k]), g2d(arms[a][k]['g']), arms[a][k]['eos'])
        fn = sum(c[x] for x in E.FN); fp = sum(c[x] for x in E.FP)
        err[a] = dict(counts=dict(c), fn=fn, fp=fp, share={x: c[x] / (fn + fp) for x in E.FN + E.FP})

    # training data audit
    sft = json.loads((R / 'primmorph_restem_r2_20261206_v1/bundle/train_sft.json').read_text())
    refs = {}
    for f in ('primmorph_selector_train_20261205_v1', 'primmorph_restem_r2pool_20261206_v1', 'primmorph_restem_ext1200_20261206_v1'):
        for s in json.loads((R / f / 'train_sources_private.json').read_text()):
            refs[s['id']] = s
    tr = []
    for x in sft:
        g = C.parse(M.dot_of(x['target']) or x['target'])
        rg = C.parse(normalize_dot(refs[x['source']]['dot'].strip().strip('"'))) if x['source'] in refs else None
        if g is None:
            continue
        tr.append(dict(edge=x['edge_f1'], nodes=g.number_of_nodes(), ref_nodes=rg.number_of_nodes() if rg is not None else None,
                       lit=literal_frac(labels(g), x['description']), ref_lit=literal_frac(labels(rg), x['description']) if rg is not None else None,
                       head=re.sub(r'\s+', ' ', (M.dot_of(x['target']) or '')[:160]), diff=refs.get(x['source'], {}).get('difficulty')))
    all_ref_nodes = []
    for s in refs.values():
        g = C.parse(normalize_dot(s['dot'].strip().strip('"')))
        if g is not None:
            all_ref_nodes.append(g.number_of_nodes())
    rng = random.Random(1); pairs = [rng.sample(tr, 2) for _ in range(400)]
    q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]  # noqa: E731
    train = dict(n=len(sft), parsed=len(tr), edge_f1_quartiles=[q([t['edge'] for t in tr], p) for p in (.1, .25, .5, .75, .9)],
                 frac_edge_1=sum(t['edge'] >= .999 for t in tr) / len(tr),
                 target_nodes_mean=statistics.mean(t['nodes'] for t in tr), target_ref_nodes_mean=statistics.mean(t['ref_nodes'] for t in tr if t['ref_nodes']),
                 pool_ref_nodes_mean_all_2000=statistics.mean(all_ref_nodes),
                 holdout_ref_nodes_mean=statistics.mean(r['nodes'] for r in rows),
                 target_nodes_quartiles=[q([t['nodes'] for t in tr], p) for p in (.1, .25, .5, .75, .9)],
                 holdout_ref_nodes_quartiles=[q([r['nodes'] for r in rows], p) for p in (.1, .25, .5, .75, .9)],
                 pool_ref_nodes_quartiles=[q(all_ref_nodes, p) for p in (.1, .25, .5, .75, .9)],
                 literal_frac_target=statistics.mean(t['lit'] for t in tr), literal_frac_ref=statistics.mean(t['ref_lit'] for t in tr if t['ref_lit'] is not None),
                 difficulty_selected=Counter(t['diff'] for t in tr), difficulty_pool=Counter(s.get('difficulty') for s in refs.values()),
                 difficulty_holdout=Counter(s['difficulty'] for s in src),
                 cross_source_header_similarity=statistics.mean(difflib.SequenceMatcher(None, a['head'], b['head']).ratio() for a, b in pairs),
                 top_headers=Counter(t['head'][:60] for t in tr).most_common(5))
    out = dict(power=power, strata=strata, format=fmt_effect, sizes=sizes, errors=err, train=train,
               biggest_losses=[{k: r[k] for k in ('k', 'diff', 'r0', 'r2', 'nodes', 'r0_nodes', 'r2_nodes')} for r in big[:8]],
               biggest_wins=[{k: r[k] for k in ('k', 'diff', 'r0', 'r2', 'nodes', 'r0_nodes', 'r2_nodes')} for r in big[-8:]])
    (H / 'diag_why_v1.json').write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main()
