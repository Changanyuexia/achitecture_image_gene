"""CONDOR evaluation metric: canonical strict Edge F1 (+ PAGED branch-edge F1), standalone.

Re-implements, without the research-tree dependencies, exactly what produced the 2026-12-08 numbers
(research/diagnostics/{decode_postprocess,edge_f1_canonical}_20261206.py, mbr_select_dev40_20261205.boot,
holdout500_score_20261206.perm_p); tests/check_against_frozen.py verifies item-by-item equality.

Pipeline per item:
  1. transport: DOT = first <![CDATA[..]]> / ```dot fence / digraph{...} span of the completion ('|' and '\\n' -> newline);
     kept only if `dot -Tjson0` parses it.
  2. salvage (same for every arm): cut at the first balanced closing brace after the first (di)graph keyword, or, if the
     generation was cut off, drop the last partial line and close the open braces; the salvaged parse replaces the
     transported one unless it is worse (parsable never becomes unparsable).
  3. both graphs are re-inserted in a canonical node order (label, degrees, neighbour labels, id) so the Hungarian
     matching of the official scorer no longer depends on declaration order;
  4. the official Text2Arch graph_metrics.py functions (similarity threshold .5) give strict Node/Edge F1;
     an unparsable prediction scores 0 (and counts in format_fail_rate).
Branch-edge F1 (PAGED): gold branch edges = edges whose source has out-degree>1 or whose target has in-degree>1;
predicted branch edges likewise, mapped to gold ids through the same strict node matching; items without gold
branch edges are excluded.

The official scorer is NOT vendored (its repository has no licence file): set TEXT2ARCH_REPO to a checkout of the
official Text2Arch code (needs evaluations/graph_metrics.py), and have Graphviz `dot` plus networkx, pandas, scipy,
scikit-learn, pygraphviz installed."""
import importlib.util
import json
import os
import random
import re
import statistics
import subprocess
from pathlib import Path

THR = 0.5
_GM = None


def gm():
    global _GM
    if _GM is None:
        repo = os.environ.get('TEXT2ARCH_REPO')
        if not repo:
            raise RuntimeError('set TEXT2ARCH_REPO to the official Text2Arch checkout (evaluations/graph_metrics.py)')
        spec = importlib.util.spec_from_file_location('official_metric', Path(repo) / 'evaluations/graph_metrics.py')
        _GM = importlib.util.module_from_spec(spec); spec.loader.exec_module(_GM)
    return _GM


def normalize_dot(value):
    return value.replace('|', '\n').replace('\\n', '\n')


def extract_dot(text):
    cdata = re.search(r'<!\[CDATA\[(.*?)\]\]>', text, flags=re.S)
    if cdata:
        return cdata.group(1).strip()
    fenced = re.search(r'```(?:dot|graphviz)?\s*(.*?)```', text, flags=re.S | re.I)
    if fenced:
        return fenced.group(1).strip()
    graph = re.search(r'(?:strict\s+)?digraph\s*[^\{]*\{.*\}', text, flags=re.S | re.I)
    if not graph:
        raise ValueError('No DOT graph found')
    return graph.group(0).strip()


def _graphviz_ok(dot):
    r = subprocess.run(['dot', '-Tjson0'], input=dot, capture_output=True, text=True, timeout=30)
    return r.returncode == 0


def dot_of(text):
    for _ in range(2):  # graphviz can time out under load: retry once, then unparsable
        try:
            try:
                d = extract_dot(normalize_dot(text))
            except ValueError:
                return None
            return d if d and _graphviz_ok(d) else None
        except subprocess.TimeoutExpired:
            pass
    return None


KW = re.compile(r'\b(?:strict\s+)?(?:di)?graph\b[^{]*\{', re.I)


def _depth_scan(s):
    depth, q, esc = 0, False, False
    for i, ch in enumerate(s):
        if q:
            esc = (ch == '\\' and not esc)
            if ch == '"' and not esc:
                q = False
            continue
        if ch == '"':
            q = True
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return i, depth, q
    return None, depth, q


def salvage(text):
    if not text:
        return None, 'none'
    m = KW.search(text)
    if not m:
        return None, 'none'
    s = text[m.start():]
    i, _, _ = _depth_scan(s)
    if i is not None:
        return s[:i + 1], 'truncate'
    body = s[:s.rfind('\n')] if '\n' in s else s
    d = 0; q = False; esc = False
    for ch in body:
        if q:
            esc = (ch == '\\' and not esc)
            if ch == '"' and not esc:
                q = False
            continue
        if ch == '"':
            q = True
        elif ch == '{':
            d += 1
        elif ch == '}':
            d -= 1
    if q or d <= 0:
        return None, 'none'
    return body + '\n' + '}' * d, 'close'


def parse(dot):
    return gm().parse_dot_content(dot) if dot and str(dot).strip() else None


def _label(g, n):
    lab = str(g.nodes[n].get('label', str(n)))
    return lab[1:-1] if lab.startswith('"') and lab.endswith('"') else lab


def canonical(g):
    lab = {n: gm().normalize_label(str(_label(g, n))) for n in g.nodes()}
    order = sorted(g.nodes(), key=lambda n: (lab[n], g.out_degree(n), g.in_degree(n), tuple(sorted(lab[s] for s in g.successors(n))),
                                             tuple(sorted(lab[p] for p in g.predecessors(n))), str(n)))
    h = g.__class__(); h.graph.update(g.graph)
    for n in order:
        h.add_node(n, **g.nodes[n])
    rank = {n: i for i, n in enumerate(order)}
    edges = list(g.edges(keys=True, data=True)) if g.is_multigraph() else [(u, v, None, d) for u, v, d in g.edges(data=True)]
    for u, v, k, d in sorted(edges, key=lambda e: (rank[e[0]], rank[e[1]], str(e[2]))):
        h.add_edge(u, v, **(d or {}))
    return h


def strict(gg, pg):
    G = gm()
    gn, pn = G.extract_node_info(gg), G.extract_node_info(pg)
    m, ug, up = G.find_best_node_matches(gn, pn, THR)
    _, _, nf1, _ = G.calculate_node_metrics(gn, pn, m, ug, up)
    _, _, ef1, _ = G.calculate_edge_metrics(G.extract_edge_info(gg), G.extract_edge_info(pg), m)
    return dict(node_f1=float(nf1), edge_f1=float(ef1))


def score(gold_dot, pred_dot):
    gg = parse(gold_dot)
    if gg is None:
        return dict(status='gt_unparsable')
    pg = parse(pred_dot) if pred_dot is not None else None
    if pg is None:
        return dict(status='pred_unparsable' if pred_dot else 'pred_missing', strict=dict(node_f1=0.0, edge_f1=0.0))
    return dict(status='ok', strict=strict(canonical(gg), canonical(pg)))


def branch_f1(gold_dot, pred_dot):
    gg = parse(gold_dot)
    if gg is None:
        return None
    gb = {(u, v) for u, v in set(gg.edges()) if gg.out_degree(u) > 1 or gg.in_degree(v) > 1}
    if not gb:
        return None
    pg = parse(pred_dot) if pred_dot else None
    if pg is None:
        return 0.0
    gg, pg = canonical(gg), canonical(pg)
    G = gm()
    m, _, _ = G.find_best_node_matches(G.extract_node_info(gg), G.extract_node_info(pg), THR)
    mp = {p: g for g, (p, _) in m.items()}
    pb = {(mp[u], mp[v]) for u, v in pg.edges() if (pg.out_degree(u) > 1 or pg.in_degree(v) > 1) and u in mp and v in mp}
    tp = len(gb & pb)
    if not tp:
        return 0.0
    p, r = tp / len(pb), tp / len(gb)
    return 2 * p * r / (p + r)


def score_completion(gold_dot, completion, want_branch=False):
    """Full per-item pipeline (transport + salvage + canonical strict [+ branch])."""
    comp = completion or ''
    a_dot = dot_of(comp) if comp else None
    sd, _ = salvage(comp)
    sd = dot_of('```dot\n' + sd + '\n```') if sd else None
    a, used = score(gold_dot, a_dot), a_dot
    if sd:
        b = score(gold_dot, sd)
        if b['status'] == 'ok' or a['status'] != 'ok':
            a, used = b, sd
    if want_branch and a['status'] != 'gt_unparsable':
        a['branch_f1'] = branch_f1(gold_dot, used if a['status'] == 'ok' else None)
    return a


def aggregate(rows):
    rs = [r for r in rows if r['status'] != 'gt_unparsable']; ok = [r for r in rs if r['status'] == 'ok']
    out = dict(n=len(rs), n_ok=len(ok), format_fail_rate=1 - len(ok) / len(rs) if rs else None)
    for m in ('node_f1', 'edge_f1'):
        out[m] = statistics.mean(r['strict'][m] for r in rs) if rs else None
        out[m + '_parsable_only'] = statistics.mean(r['strict'][m] for r in ok) if ok else None
    bs = [r['branch_f1'] for r in rows if r.get('branch_f1') is not None]
    if bs:
        out['branch_edge_f1'] = sum(bs) / len(bs); out['n_branch_items'] = len(bs)
    return out


def boot(diffs, n=10000, seed=20261205):
    """Paired bootstrap of the mean difference (95% percentile CI)."""
    rng = random.Random(seed); k = len(diffs)
    means = sorted(sum(diffs[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return dict(mean=sum(diffs) / k, ci95=[means[int(.025 * n)], means[int(.975 * n) - 1]],
                wins=sum(d > 1e-9 for d in diffs), losses=sum(d < -1e-9 for d in diffs), ties=sum(abs(d) <= 1e-9 for d in diffs))


def perm_p(d, n=10000, seed=20261206):
    """Two-sided sign-flip permutation p-value of the mean paired difference."""
    rng = random.Random(seed); obs = abs(statistics.mean(d))
    return sum(abs(sum(x if rng.random() < .5 else -x for x in d)) / len(d) >= obs - 1e-12 for _ in range(n)) / n


def gold_text2arch(s):
    return normalize_dot(s['dot'].strip().strip('"'))


def gold_paged(r):
    return normalize_dot(r['reference_dot'])
