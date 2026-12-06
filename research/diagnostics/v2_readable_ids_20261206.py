"""Rewrite numeric DOT node ids to readable label-derived ids (2026-12-06, v2 stage-1 data fix).

Diagnosis: 1512/2000 gold-SFT targets use numeric ids (`158 [label="..."]`); all 23 g2000 holdout format failures are
greedy loops enumerating such numbered node lines. This rewrite keeps the graph identical (same labels, edges,
attributes, clusters) and only renames node ids: numeric id -> sanitized label (deduplicated with _2, _3 ...);
unlabeled numeric nodes keep their id (Graphviz would display the id as the label). A small DOT lexer distinguishes node-id tokens from attribute values (fontsize=10).
Every rewrite is verified exactly (pygraphviz): under the id mapping, node attributes, edges with attributes and
subgraph membership must be identical; otherwise the original target is kept and counted.
Usage: v2_readable_ids_20261206.py IN.json OUT.json  (rows with a 'target' field holding a ```dot fenced DOT)."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

TOK = re.compile(r'"(?:\\.|[^"\\])*"|<[^<>]*(?:<[^<>]*>[^<>]*)*>|//[^\n]*|/\*.*?\*/|#[^\n]*|->|--|[A-Za-z_\x80-\uffff][\w\x80-\uffff]*|-?(?:\d+\.?\d*|\.\d+)|\s+|.', re.S)
KEYWORDS = {'graph', 'digraph', 'subgraph', 'node', 'edge', 'strict'}


def _ident(label, used):
    base = re.sub(r'[^0-9A-Za-z_]+', '_', label).strip('_')[:40] or 'node'
    if base[0].isdigit():
        base = 'n_' + base
    if base.lower() in KEYWORDS:
        base += '_'
    cand, i = base, 2
    while cand in used:
        cand, i = f'{base}_{i}', i + 1
    used.add(cand)
    return cand


def rewrite_dot(dot, return_mapping=False):
    toks = TOK.findall(dot)
    sig = [i for i, t in enumerate(toks) if not (t.isspace() or t.startswith(('//', '/*', '#')))]
    pos = {i: j for j, i in enumerate(sig)}
    numeric_node = set()
    for j, i in enumerate(sig):
        t = toks[i]
        if not re.fullmatch(r'-?(?:\d+\.?\d*|\.\d+)', t):
            continue
        prev = toks[sig[j - 1]] if j else ''
        nxt = toks[sig[j + 1]] if j + 1 < len(sig) else ''
        if prev == '=':  # attribute value
            continue
        if prev in ('{', '}', ';', '->', '--', ',', '') or prev == ']' or (prev not in ('=',) and nxt in ('[', '->', '--', ';', '}', ':')):
            # inside an attribute list, a bare number before '=' would be a key (never in practice) -> skip
            if nxt == '=':
                continue
            numeric_node.add(i)
    if not numeric_node:
        return (dot, {}) if return_mapping else (dot, 0)
    labels = {}
    for i in numeric_node:  # label from `ID [ ... label="..." ... ]`
        j = pos[i]
        if j + 1 < len(sig) and toks[sig[j + 1]] == '[':
            k = j + 2
            while k < len(sig) and toks[sig[k]] != ']':
                if toks[sig[k]] == 'label' and k + 2 < len(sig) and toks[sig[k + 1]] == '=':
                    v = toks[sig[k + 2]]
                    labels.setdefault(toks[i], v[1:-1] if v.startswith('"') else v)
                k += 1
    existing = {t for t in toks if re.fullmatch(r'[A-Za-z_][\w]*', t)}
    used, mapping = set(existing), {}
    for i in sorted(numeric_node):  # unlabeled numeric nodes keep their id: Graphviz shows the id as the label
        t = toks[i]
        if t not in mapping and t in labels:
            mapping[t] = _ident(labels[t], used)
    for i in numeric_node:
        toks[i] = mapping.get(toks[i], toks[i])
    return (''.join(toks), mapping) if return_mapping else (''.join(toks), len(mapping))


def _exact_same(old, new, mapping):
    """Parse both with pygraphviz; the id mapping must carry nodes (with attributes), edges (with attributes) and
    cluster membership over exactly. Canonical F1 is not used: it is ambiguous for repeated labels."""
    import pygraphviz as pgv
    try:
        a, b = pgv.AGraph(string=old), pgv.AGraph(string=new)
    except Exception:
        return False
    m = lambda n: mapping.get(str(n), str(n))  # noqa: E731
    na = {m(n): dict(a.get_node(n).attr) for n in a.nodes()}
    nb = {str(n): dict(b.get_node(n).attr) for n in b.nodes()}
    if na != nb:
        return False
    ea = sorted((m(u), m(v), tuple(sorted(dict(e.attr).items()))) for e in a.edges() for u, v in [(e[0], e[1])])
    eb = sorted((str(e[0]), str(e[1]), tuple(sorted(dict(e.attr).items()))) for e in b.edges())
    if ea != eb:
        return False
    ca = sorted((g.name, sorted(m(n) for n in g.nodes())) for g in a.subgraphs_iter())
    cb = sorted((g.name, sorted(str(n) for n in g.nodes())) for g in b.subgraphs_iter())
    return ca == cb


def rewrite_target(target):
    m = re.search(r'```dot\n(.*?)```', target, re.S)
    if not m:
        return target, 'no_fence'
    new, mapping = rewrite_dot(m.group(1), return_mapping=True)
    if not mapping:
        return target, 'unchanged'
    if not _exact_same(m.group(1), new, mapping):
        return target, 'verify_failed'
    return target[:m.start(1)] + new + target[m.end(1):], 'rewritten'


def selftest():
    d = 'digraph {\n  node [fontsize=10];\n  158 [label="Anticipated features"]\n  2 [label="Concat"]\n  3\n  158 -> 2 [penwidth=2]\n  2 -> 3\n  x [label="12"]\n  subgraph cluster_1 { 3; }\n}'
    new, n = rewrite_dot(d)
    assert n == 2, (n, new)
    assert 'Anticipated_features -> Concat' in new and 'fontsize=10' in new and 'penwidth=2' in new and 'Concat -> 3' in new, new
    assert 'cluster_1' in new and 'label="12"' in new, new
    t, st = rewrite_target('```dot\n' + d + '\n```')
    assert st == 'rewritten', st
    assert rewrite_dot('digraph { a -> b }')[1] == 0
    print('selftest ok')


def main(inp, outp):
    rows = json.loads(Path(inp).read_text())
    stats = {}
    for r in rows:
        r['target'], st = rewrite_target(r['target'])
        stats[st] = stats.get(st, 0) + 1
    Path(outp).write_text(json.dumps(rows, ensure_ascii=False))
    print(json.dumps(dict(rows=len(rows), **stats)))


if __name__ == '__main__':
    selftest()
    if len(sys.argv) == 3:
        main(sys.argv[1], sys.argv[2])
