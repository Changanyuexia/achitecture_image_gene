"""v2 stage 1, change A: reference-aligned rewrite of a self-generated DOT (training split only), 2026-12-06.

rewrite(pred_dot, ref_dot, mode) keeps the model's own DOT surface (graph/node/edge default attributes, clusters,
shapes, layout directives) and moves its node/edge content to the training reference:
  1. Nodes are matched with the official strict matcher (label similarity, Hungarian, tau .5) on canonically ordered
     graphs (edge_f1_canonical_20261206), so the result does not depend on declaration order.
  2. matched predicted nodes take the reference label; unmatched predicted nodes are deleted (with their edges);
     unmatched reference nodes are added at the root with the reference label.
  3. edges: mode 'labels' keeps the model's edges among kept nodes and adds reference edges that touch an added node;
     mode 'full' replaces the edge set by the reference edges (mapped to kept/added node ids); a reference edge that
     the model also drew keeps the model's edge attributes.
Returns (dot_text, stats). Never used on dev40 / holdout sets. CPU only."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402

GM, THR = C.GM, 0.5


def _strip(lab):
    lab = str(lab)
    return lab[1:-1] if lab.startswith('"') and lab.endswith('"') else lab


def rewrite(pred_dot, ref_dot, mode='full'):
    import pygraphviz as pgv
    pg, rg = C.parse(pred_dot), C.parse(ref_dot)
    if pg is None or rg is None:
        return None, dict(status='unparsable')
    try:
        A = pgv.AGraph(string=pred_dot)
    except Exception as exc:  # noqa: BLE001
        return None, dict(status='agraph_failed', error=str(exc)[:120])
    pc, rc = C.canonical(pg), C.canonical(rg)
    pn, rn = GM.extract_node_info(pc), GM.extract_node_info(rc)
    m, ug, up = GM.find_best_node_matches(rn, pn, THR)
    ref2pred = {g: p for g, (p, _) in m.items()}
    old_edges = {(str(e[0]), str(e[1])): dict(e.attr) for e in A.edges()}
    for g, p in ref2pred.items():
        A.get_node(p).attr['label'] = _strip(rn[g])
    for p in up:
        if A.has_node(p):
            A.delete_node(p)
    taken = set(A.nodes())
    for i, g in enumerate(sorted(ug, key=str)):
        nid = f'ref_{i}'
        while nid in taken:
            nid += '_'
        taken.add(nid); ref2pred[g] = nid
        A.add_node(nid, label=_strip(rn[g]))
    added = set(ug)
    ref_edges = {(ref2pred[u], ref2pred[v]): u for u, v in GM.extract_edge_info(rc)}
    if mode == 'full':
        for u, v in list(A.edges()):
            A.delete_edge(u, v)
        for (u, v) in ref_edges:
            A.add_edge(u, v, **old_edges.get((u, v), {}))
    elif mode == 'labels':
        for (u, v), gu in ref_edges.items():
            if (u in {ref2pred[x] for x in added} or v in {ref2pred[x] for x in added}) and not A.has_edge(u, v):
                A.add_edge(u, v)
    else:
        raise ValueError(mode)
    text = A.to_string()
    stats = dict(status='ok', matched=len(m), relabeled=sum(1 for g, (p, _) in m.items() if GM.normalize_label(rn[g]) != GM.normalize_label(pn[p])),
                 deleted=len(up), added=len(ug), ref_nodes=len(rn), pred_nodes=len(pn))
    return text, stats


def _selftest():
    ref = 'digraph{a[label="Conv"];b[label="ReLU"];c[label="+"];d[label="Output"];a->b;b->c;a->c;c->d}'
    pred = ('digraph G{rankdir=LR;node[shape=box];subgraph cluster_x{label="Block";p[label="Conv 3x3, 64"];q[label="ReLU"]}'
            'r[label="Input Image"];r->p;p->q;q->s;s[label="output"]}')
    for mode in ('full', 'labels'):
        out, st = rewrite(pred, ref, mode)
        sc = C.score(ref, out)['strict']
        print(mode, st, sc)
        assert st['status'] == 'ok' and sc['node_f1'] > .99
        if mode == 'full':
            assert sc['edge_f1'] > .99 and 'cluster_x' in out and 'rankdir' in out
    # order invariance of the rewrite result's score
    import random
    rng = random.Random(0)
    outs = set()
    for _ in range(10):
        lines = ['p[label="Conv 3x3, 64"]', 'q[label="ReLU"]', 'r[label="Input Image"]', 's[label="output"]']
        rng.shuffle(lines)
        p2 = 'digraph G{' + ';'.join(lines) + ';r->p;p->q;q->s}'
        o, _ = rewrite(p2, ref, 'full')
        outs.add(round(C.score(ref, o)['strict']['edge_f1'], 9))
    assert outs == {1.0}, outs
    print('selftest ok')


if __name__ == '__main__':
    _selftest()
