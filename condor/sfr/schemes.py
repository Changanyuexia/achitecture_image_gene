"""Verifiable annotation-scheme transforms for SWAP / SFR (2026-12-09).

A diagram is a Graph: ordered nodes {id: label} and ordered edges [(u, v, label|None)]. A scheme is a composition of
six transform families, each a pure, deterministic program on Graph (or on the output syntax):
  naming     : node label style  in {keep, lower, upper, title, snake, camel}
  gateway    : keep | insert  (insert a junction node "split"/"merge" at every fan-out / fan-in point)
  chain      : keep | merge   (merge every maximal linear chain a->b->...->z with in=out=1 interiors into one node)
  direction  : keep | reverse (reverse every edge)
  edgelabel  : keep | node    (edge label becomes an intermediate node u -> [label] -> v)
  syntax     : dot | mermaid | plantuml
Correctness is checked by graph isomorphism with label equality (is_iso), so T(gold) is exact by construction and
model outputs can be judged without a human or an LLM judge.
"""
import re, random, itertools
from dataclasses import dataclass, field
import networkx as nx

# ----------------------------------------------------------------------------------------------------- graph
@dataclass
class Graph:
    nodes: dict = field(default_factory=dict)          # id -> label (insertion ordered)
    edges: list = field(default_factory=list)          # (u, v, label or None)

    def copy(self):
        return Graph(dict(self.nodes), list(self.edges))

    def nx(self):
        g = nx.MultiDiGraph()
        for n, l in self.nodes.items():
            g.add_node(n, label=norm(l))
        for u, v, l in self.edges:
            g.add_edge(u, v, label=norm(l) if l else '')
        return g


def norm(s):
    # '"' -> "'": Mermaid/PlantUML string literals cannot carry double quotes, so comparison treats them as equal
    return re.sub(r'\s+', ' ', str(s).replace('"', "'")).strip()


def is_iso(a, b, edge_labels=True):
    nm = lambda x, y: x['label'] == y['label']  # noqa: E731
    em = (lambda x, y: sorted(d['label'] for d in x.values()) == sorted(d['label'] for d in y.values())) if edge_labels else None
    return nx.is_isomorphic(a.nx(), b.nx(), node_match=nm, edge_match=em)


# ----------------------------------------------------------------------------------------------------- DOT in/out
_ID = r'(?:"(?:[^"\\]|\\.)*"|[A-Za-z_\x80-￿][\w\x80-￿]*|-?\d+(?:\.\d+)?)'


def _unq(s):
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        s = re.sub(r'\\(.)', lambda m: ' ' if m.group(1) == 'n' else m.group(1), s[1:-1])
    return s.replace('\\n', ' ')


def _attrs(s):
    out = {}
    for k, v in re.findall(r'(\w+)\s*=\s*(' + _ID + ')', s or ''):
        out[k] = _unq(v)
    return out


def from_dot(dot):
    """Parse DOT with pydot; subgraphs/clusters are flattened, default node/edge/graph attribute statements ignored."""
    import pydot
    gs = pydot.graph_from_dot_data(dot)
    if not gs:
        raise ValueError('unparsable DOT')
    g = Graph()
    SKIP = {'node', 'edge', 'graph'}

    def nid(x):
        return _unq(str(x))

    def walk(pg):
        for n in pg.get_nodes():
            name = nid(n.get_name())
            if name in SKIP:
                continue
            lab = n.get('label')
            if name not in g.nodes or lab is not None:
                g.nodes[name] = _unq(lab) if lab is not None else g.nodes.get(name, name)
        for e in pg.get_edges():
            u, v = nid(e.get_source()), nid(e.get_destination())
            for x in (u, v):
                g.nodes.setdefault(x, x)
            lab = e.get('label')
            g.edges.append((u, v, _unq(lab) if lab not in (None, '', '""') else None))
        for sg in pg.get_subgraphs():
            walk(sg)
    walk(gs[0])
    return g


def _q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def to_dot(g):
    ids = {n: f'n{i}' for i, n in enumerate(g.nodes)}
    lines = ['digraph G {'] + [f'  {ids[n]} [label={_q(l)}];' for n, l in g.nodes.items()]
    lines += [f'  {ids[u]} -> {ids[v]}' + (f' [label={_q(l)}]' if l else '') + ';' for u, v, l in g.edges]
    return '\n'.join(lines + ['}'])


def to_mermaid(g):
    ids = {n: f'n{i}' for i, n in enumerate(g.nodes)}
    esc = lambda s: norm(s)  # noqa: E731
    lines = ['flowchart TD'] + [f'  {ids[n]}["{esc(l)}"]' for n, l in g.nodes.items()]
    lines += [f'  {ids[u]} -->' + (f'|"{esc(l)}"|' if l else '') + f' {ids[v]}' for u, v, l in g.edges]
    return '\n'.join(lines)


def to_plantuml(g):
    ids = {n: f'n{i}' for i, n in enumerate(g.nodes)}
    esc = lambda s: norm(s)  # noqa: E731
    lines = ['@startuml'] + [f'rectangle "{esc(l)}" as {ids[n]}' for n, l in g.nodes.items()]
    lines += [f'{ids[u]} --> {ids[v]}' + (f' : {esc(l)}' if l else '') for u, v, l in g.edges]
    return '\n'.join(lines + ['@enduml'])


def from_mermaid(code):
    g = Graph(); lab = {}
    for line in code.splitlines():
        s = line.strip()
        m = re.match(r'^([A-Za-z_]\w*)\["(.*)"\]$', s)
        if m:
            g.nodes[m.group(1)] = m.group(2); continue
        m = re.match(r'^([A-Za-z_]\w*)(?:\["(.*?)"\])?\s*-->\s*(?:\|"?(.*?)"?\|)?\s*([A-Za-z_]\w*)(?:\["(.*?)"\])?$', s)
        if m:
            u, ul, el, v, vl = m.groups()
            for n, l in ((u, ul), (v, vl)):
                if n not in g.nodes or l:
                    g.nodes[n] = l if l else g.nodes.get(n, n)
            g.edges.append((u, v, el or None))
    return g


def from_plantuml(code):
    g = Graph()
    for line in code.splitlines():
        s = line.strip()
        m = re.match(r'^(?:rectangle|component|node|agent)\s+"(.*)"\s+as\s+(\w+)', s)
        if m:
            g.nodes[m.group(2)] = m.group(1); continue
        m = re.match(r'^(\w+)\s*-+>\s*(\w+)(?:\s*:\s*(.*))?$', s)
        if m:
            u, v, l = m.groups()
            for n in (u, v):
                g.nodes.setdefault(n, n)
            g.edges.append((u, v, l.strip() if l else None))
    return g


EMIT = {'dot': to_dot, 'mermaid': to_mermaid, 'plantuml': to_plantuml}
PARSE = {'dot': from_dot, 'mermaid': from_mermaid, 'plantuml': from_plantuml}


def detect_syntax(text):
    t = text or ''
    if '@startuml' in t:
        return 'plantuml'
    if re.search(r'^\s*(flowchart|graph)\s+(TD|TB|LR|RL|BT)\b', t, re.M):
        return 'mermaid'
    if re.search(r'\b(di)?graph\b[^{]*\{', t):
        return 'dot'
    return None


# ----------------------------------------------------------------------------------------------------- transforms
def _words(s):
    s = re.sub(r'([a-z])([A-Z][a-z])', r'\1 \2', norm(s))
    return [w for w in re.split(r'[\s_\-/]+', s) if w]


NAMING = {
    'keep': lambda s: s,
    'lower': lambda s: norm(s).lower(),
    'upper': lambda s: norm(s).upper(),
    'title': lambda s: ' '.join(w[:1].upper() + w[1:].lower() for w in _words(s)),
    'snake': lambda s: '_'.join(w.lower() for w in _words(s)),
    'camel': lambda s: ''.join((w.lower() if i == 0 else w[:1].upper() + w[1:].lower()) for i, w in enumerate(_words(s))),
}


def naming(g, style):
    h = g.copy(); f = NAMING[style]; h.nodes = {n: f(l) for n, l in g.nodes.items()}; return h


def gateway(g, mode):
    if mode == 'keep':
        return g.copy()
    h = g.copy(); outs, ins = {}, {}
    for i, (u, v, l) in enumerate(g.edges):
        outs.setdefault(u, []).append(i); ins.setdefault(v, []).append(i)
    edges = [list(e) for e in g.edges]; new = []
    for n in list(g.nodes):
        if len(outs.get(n, [])) > 1:
            j = f'{n}__split'; h.nodes[j] = 'split'; new.append([n, j, None])
            for i in outs[n]:
                edges[i][0] = j
    for n in list(g.nodes):
        if len(ins.get(n, [])) > 1:
            j = f'{n}__merge'; h.nodes[j] = 'merge'; new.append([j, n, None])
            for i in ins[n]:
                edges[i][1] = j
    h.edges = [tuple(e) for e in edges + new]
    return h


def chain(g, mode, sep=' / '):
    if mode == 'keep':
        return g.copy()
    ind, outd = {n: 0 for n in g.nodes}, {n: 0 for n in g.nodes}
    for u, v, _ in g.edges:
        outd[u] += 1; ind[v] += 1
    nxt = {u: v for u, v, l in g.edges if outd[u] == 1 and ind[v] == 1 and u != v and not l}
    prv = {v: u for u, v in nxt.items()}
    rep, seen = {}, set()
    for n in g.nodes:
        if n in seen or n in prv:
            continue
        run = [n]; seen.add(n)
        while run[-1] in nxt and nxt[run[-1]] not in seen:
            run.append(nxt[run[-1]]); seen.add(run[-1])
        for m in run:
            rep[m] = (run[0], run)
    for n in g.nodes:  # pure cycles of in=out=1 nodes stay as they are
        rep.setdefault(n, (n, [n]))
    h = Graph()
    for n in g.nodes:
        head, run = rep[n]
        if head == n:
            h.nodes[n] = sep.join(g.nodes[m] for m in run)
    internal = {(a, b) for _, (h0, run) in rep.items() for a, b in zip(run, run[1:])}
    for u, v, l in g.edges:
        if (u, v) in internal and not l:
            continue
        h.edges.append((rep[u][0], rep[v][0], l))
    return h


def direction(g, mode):
    h = g.copy()
    if mode == 'reverse':
        h.edges = [(v, u, l) for u, v, l in g.edges]
    return h


def edgelabel(g, mode):
    if mode == 'keep':
        return g.copy()
    h = Graph(dict(g.nodes), [])
    for i, (u, v, l) in enumerate(g.edges):
        if l:
            m = f'__el{i}'; h.nodes[m] = l; h.edges += [(u, m, None), (m, v, None)]
        else:
            h.edges.append((u, v, None))
    return h


FAMILIES = {'naming': list(NAMING), 'gateway': ['keep', 'insert'], 'chain': ['keep', 'merge'],
            'direction': ['keep', 'reverse'], 'edgelabel': ['keep', 'node'], 'syntax': ['dot', 'mermaid', 'plantuml']}
IDENTITY = dict(naming='keep', gateway='keep', chain='keep', direction='keep', edgelabel='keep', syntax='dot')
ORDER = ['edgelabel', 'chain', 'gateway', 'direction', 'naming']  # graph transforms, then syntax at emission


def apply(g, scheme):
    """scheme: dict family -> option (missing = identity). Returns the transformed Graph (syntax not applied)."""
    s = dict(IDENTITY, **scheme); h = g
    for f in ORDER:
        h = {'naming': naming, 'gateway': gateway, 'chain': chain, 'direction': direction, 'edgelabel': edgelabel}[f](h, s[f])
    return h


def render(g, scheme):
    s = dict(IDENTITY, **scheme)
    code = EMIT[s['syntax']](apply(g, s))
    fence = {'dot': 'dot', 'mermaid': 'mermaid', 'plantuml': 'plantuml'}[s['syntax']]
    return f'```{fence}\n{code}\n```'


def sample_scheme(rng, families=None, nontrivial=True):
    fams = families or list(FAMILIES)
    while True:
        s = {f: rng.choice(FAMILIES[f]) for f in fams}
        if not nontrivial or any(s[f] != IDENTITY[f] for f in s):
            return s


def applicable(g, scheme):
    """True when every non-identity family in scheme actually changes g (so following it is observable)."""
    s = dict(IDENTITY, **scheme)
    for f, o in s.items():
        if f == 'syntax' or o == IDENTITY[f]:
            continue
        one = apply(g, {f: o})
        if is_iso(one, g) if f != 'naming' else one.nodes == g.nodes:
            return False
    return True


def parse_output(text):
    """Model output -> (syntax, Graph) using the fenced block if present."""
    m = re.findall(r'```[a-zA-Z0-9_+-]*\n(.*?)```', text or '', re.S)
    code = max(m, key=len) if m else (text or '')
    syn = detect_syntax(code)
    if syn is None:
        return None, None
    try:
        return syn, PARSE[syn](code)
    except Exception:
        return syn, None
