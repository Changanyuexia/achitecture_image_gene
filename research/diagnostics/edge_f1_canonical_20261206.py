"""Node-order-invariant ("canonical") Text2Arch graph scores, 2026-12-06 (fix for D6).

Problem: both official scorers build the Hungarian cost matrix in node-declaration order, so ties between equally
similar labels are broken by order; reordering the declarations of the SAME graph changes Edge F1 (we saw 6/11 items,
.796 -> .624 when prediction order was reversed).
Fix (no change to any official formula): before scoring, rebuild each parsed graph with nodes inserted in a canonical
order that does not depend on declaration order -- key = (normalized label, out-degree, in-degree, sorted normalized
labels of successors, of predecessors, node id) -- and edges in sorted order. Then the unchanged official functions
are called. Two scorers:
  strict   = evaluations/graph_metrics.py functions (all reference edges count; what we used before), tau .5
  official = evaluations/text_metrics.py functions (README script: edges only among matched nodes), tau .5
Also: perm_mean(k) = mean over k random declaration orders (diagnostic), and invariance_check() that reorders a graph
20 times and asserts the canonical score never changes.
Format gate: a prediction that does not parse scores 0 in the zero-on-error aggregate and is counted in fail_rate.
"""
import json
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import official_text2arch_eval_20261206 as O  # noqa: E402

GM, TM, THR = M.metric, O.TM, 0.5


def _nl(x):
    return GM.normalize_label(str(x))


def _label(g, n):
    lab = g.nodes[n].get('label', str(n))
    lab = str(lab)
    return lab[1:-1] if lab.startswith('"') and lab.endswith('"') else lab


def canonical(g, order=None):
    """Return a copy of nx graph g with nodes/edges inserted canonically (order=None) or in the given node order."""
    lab = {n: _nl(_label(g, n)) for n in g.nodes()}
    if order is None:
        key = lambda n: (lab[n], g.out_degree(n), g.in_degree(n), tuple(sorted(lab[s] for s in g.successors(n))),  # noqa: E731
                         tuple(sorted(lab[p] for p in g.predecessors(n))), str(n))
        order = sorted(g.nodes(), key=key)
    h = g.__class__()
    h.graph.update(g.graph)
    for n in order:
        h.add_node(n, **g.nodes[n])
    rank = {n: i for i, n in enumerate(order)}
    edges = list(g.edges(keys=True, data=True)) if g.is_multigraph() else [(u, v, None, d) for u, v, d in g.edges(data=True)]
    for u, v, k, d in sorted(edges, key=lambda e: (rank[e[0]], rank[e[1]], str(e[2]))):
        h.add_edge(u, v, **(d or {}))
    return h


def _strict(gg, pg):
    gn, pn = GM.extract_node_info(gg), GM.extract_node_info(pg)
    ge, pe = GM.extract_edge_info(gg), GM.extract_edge_info(pg)
    m, ug, up = GM.find_best_node_matches(gn, pn, THR)
    _, _, nf1, _ = GM.calculate_node_metrics(gn, pn, m, ug, up)
    _, _, ef1, _ = GM.calculate_edge_metrics(ge, pe, m)
    return dict(node_f1=float(nf1), edge_f1=float(ef1))


def _official(gg, pg):
    m = TM.find_matching_nodes_hungarian(gg, pg, THR)
    _, _, nf1 = TM.calculate_node_metrics(gg, pg, m)
    ep, er, _ = TM.calculate_edge_metrics(gg, pg, m)
    return dict(node_f1=float(nf1), edge_f1=float(2 * ep * er / (ep + er)) if ep + er else 0.0, edge_p=float(ep), edge_r=float(er))


def parse(dot):
    return GM.parse_dot_content(dot) if dot and str(dot).strip() else None


def score(gold_dot, pred_dot, mode='canonical', rng=None):
    """mode: raw (declaration order, = previous scoring) | canonical | perm (one random order, needs rng).
    Returns dict(status, strict={node_f1,edge_f1}, official={...})."""
    gg = parse(gold_dot)
    if gg is None:
        return dict(status='gt_unparsable')
    pg = parse(pred_dot) if pred_dot is not None else None
    if pg is None:
        z = dict(node_f1=0.0, edge_f1=0.0)
        return dict(status='pred_unparsable' if pred_dot else 'pred_missing', strict=z, official=dict(z, edge_p=0.0, edge_r=0.0))
    if mode == 'canonical':
        gg, pg = canonical(gg), canonical(pg)
    elif mode == 'perm':
        go, po = list(gg.nodes()), list(pg.nodes())
        rng.shuffle(go); rng.shuffle(po)
        gg, pg = canonical(gg, go), canonical(pg, po)
    return dict(status='ok', strict=_strict(gg, pg), official=_official(gg, pg))


def perm_mean(gold_dot, pred_dot, k=20, seed=0):
    rng = random.Random(seed)
    rs = [score(gold_dot, pred_dot, 'perm', rng) for _ in range(k)]
    if rs[0]['status'] != 'ok':
        return rs[0]
    return dict(status='ok', **{s: {m: statistics.mean(r[s][m] for r in rs) for m in ('node_f1', 'edge_f1')} for s in ('strict', 'official')},
                spread={s: max(r[s]['edge_f1'] for r in rs) - min(r[s]['edge_f1'] for r in rs) for s in ('strict', 'official')})


def invariance_check(gold_dot, pred_dot, k=20, seed=1):
    """Reorder declarations of BOTH graphs k times; canonical score must be identical every time.
    Returns (n_distinct_canonical, n_distinct_raw) for strict Edge F1."""
    gg, pg = parse(gold_dot), parse(pred_dot)
    if gg is None or pg is None:
        return None
    rng = random.Random(seed)
    canon, raw = set(), set()
    for _ in range(k):
        go, po = list(gg.nodes()), list(pg.nodes())
        rng.shuffle(go); rng.shuffle(po)
        g2, p2 = canonical(gg, go), canonical(pg, po)
        raw.add(round(_strict(g2, p2)['edge_f1'], 12))
        canon.add(round(_strict(canonical(g2), canonical(p2))['edge_f1'], 12))
    return len(canon), len(raw)


def aggregate(rows, scorer):
    """rows: score() dicts. zero-on-error mean over all non-gt-failure rows + format fail rate + parsable-only mean."""
    rs = [r for r in rows if r['status'] != 'gt_unparsable']
    ok = [r for r in rs if r['status'] == 'ok']
    out = dict(n=len(rs), n_ok=len(ok), format_fail_rate=1 - len(ok) / len(rs) if rs else None)
    for m in ('node_f1', 'edge_f1'):
        out[m] = statistics.mean(r[scorer][m] for r in rs) if rs else None
        out[m + '_parsable_only'] = statistics.mean(r[scorer][m] for r in ok) if ok else None
    return out


if __name__ == '__main__':
    # Self-test on the cached official-checkpoint predictions where order sensitivity was first seen is done by
    # holdout_canonical_20261206.py; here: a tiny tie case.
    gold = 'digraph{a[label="Conv"];b[label="Conv"];c[label="Pool"];a->c}'
    pred = 'digraph{y[label="Conv"];x[label="Conv"];z[label="Pool"];x->z}'
    print('raw', score(gold, pred, 'raw')['strict'], 'canonical', score(gold, pred)['strict'], 'inv', invariance_check(gold, pred))
    print(json.dumps(perm_mean(gold, pred)))
