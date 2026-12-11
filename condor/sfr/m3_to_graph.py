"""M3Bench (OmniDiagram) text->code test rows -> directed graphs (gold DOT) for Edge F1 evaluation, 2026-12-08.
Supported (graph-shaped) types. Mermaid: flowchart/graph, block-beta, erDiagram, classDiagram, sequenceDiagram,
C4*. PlantUML: sequence/component/deployment/class/use-case/activity-free element diagrams (elements + arrows).
Non-graph types (timeline, journey, kanban, gantt, gitGraph, mindmap, PlantUML activity) are excluded, as are rows
whose parse gives < 2 nodes or 0 edges. Node label = display label (alias resolved, quotes/markup stripped);
an edge = (source, target) once (duplicates collapsed); edge labels dropped (the metric ignores them).
Arrow direction: the side with the arrow head is the target; '<|--', '<--', '<..', '*--', 'o--' style heads on the
left reverse the pair; undirected '--'/'..' keep textual order."""
import json, re, sys
from collections import Counter
from pathlib import Path
import pandas as pd

ID = r'[A-Za-z_][\w.]*'


def clean(s):
    s = str(s).strip().strip('"').strip("'").strip()
    s = re.sub(r'<br\s*/?>', ' ', s); s = s.replace('\\n', ' ')
    s = re.sub(r'[*_`]+', '', s)
    return re.sub(r'\s+', ' ', s).strip()


class G:
    def __init__(self):
        self.label, self.order, self.edges = {}, [], []

    def node(self, i, lab=None):
        i = i.strip()
        if not i:
            return None
        if i not in self.label:
            self.order.append(i); self.label[i] = clean(lab) if lab else clean(i)
        elif lab:
            self.label[i] = clean(lab)
        return i

    def edge(self, a, b):
        a, b = self.node(a), self.node(b)
        if a and b and (a, b) not in self.edges:
            self.edges.append((a, b))

    def dot(self):
        q = lambda s: s.replace('\\', '\\\\').replace('"', '\\"')  # noqa: E731
        ids = {n: f'n{k}' for k, n in enumerate(self.order)}
        lines = ['digraph G {'] + [f'  {ids[n]} [label="{q(self.label[n])}"];' for n in self.order]
        lines += [f'  {ids[a]} -> {ids[b]};' for a, b in self.edges]
        return '\n'.join(lines + ['}'])


# ---------------------------------------------------------------- Mermaid
MNODE = re.compile(r'(' + ID + r')\s*(\(\(\((.+?)\)\)\)|\(\((.+?)\)\)|\(\[(.+?)\]\)|\[\[(.+?)\]\]|\[\((.+?)\)\]|\[/(.+?)[/\\]\]|\[\\(.+?)[/\\]\]|\[(.+?)\]|\{\{(.+?)\}\}|\{(.+?)\}|\((.+?)\)|>(.+?)\])')
MARROW = re.compile(r'\s*(<?[-=.]{2,}[>xo]?|<?-\.+->?|~~~)\s*(?:\|([^|]*)\|\s*)?')


def m_flow(lines):
    g = G()
    for ln in lines:
        ln = re.sub(r':::\w+', '', ln).strip()
        if not ln or ln.startswith(('%%', 'classDef', 'class ', 'style', 'linkStyle', 'click', 'subgraph', 'end', 'direction', 'block:', 'columns', 'title')):
            if ln.startswith('subgraph'):
                pass
            continue
        # inline 'A -- text --> B'
        ln = re.sub(r'--\s+[^->|]+?\s+-->', '-->', ln); ln = re.sub(r'==\s+[^=>|]+?\s+==>', '==>', ln); ln = re.sub(r'-\.\s+[^.>|]+?\s+\.->', '-.->', ln)
        parts = re.split(r'\s*(?:<?[-=]{2,}[>xo]?|<?-\.+->|-\.-)\s*(?:\|[^|]*\|\s*)?', ln)
        nodes = []
        for p in parts:
            p = p.strip()
            if not p:
                continue
            ids = []
            for chunk in p.split('&'):
                chunk = chunk.strip(); m = MNODE.match(chunk)
                if m:
                    lab = next(x for x in m.groups()[2:] if x is not None); ids.append(g.node(m.group(1), lab))
                elif re.fullmatch(ID, chunk):
                    ids.append(g.node(chunk))
            nodes.append(ids)
        if len(parts) > 1 and len(nodes) == len(parts):
            arrows = re.findall(r'(<?[-=]{2,}[>xo]?|<?-\.+->|-\.-)', ln)
            for (A, B), arr in zip(zip(nodes, nodes[1:]), arrows):
                for a in A:
                    for b in B:
                        if arr.startswith('<') and not arr.endswith(('>', 'x', 'o')):
                            g.edge(b, a)
                        else:
                            g.edge(a, b)
    return g


def m_er(lines):
    g = G()
    for ln in lines:
        m = re.match(r'\s*("?[\w\- ]+"?)\s*(\|\||\|o|o\||\}\||\|\{|\}o|o\{)(--|\.\.)(\|\||\|o|o\||\}\||\|\{|\}o|o\{)\s*("?[\w\- ]+"?)\s*:', ln)
        if m:
            g.edge(m.group(1).strip().strip('"'), m.group(5).strip().strip('"')); continue
        m = re.match(r'\s*("?[\w\- ]+"?)\s*(?:\["?([^\]"]+)"?\])?\s*\{\s*$', ln)
        if m:
            g.node(m.group(1).strip().strip('"'), m.group(2))
    return g


CREL = re.compile(r'^\s*(' + ID + r')\s*(?:"[^"]*"\s*)?(<\|--|<\|\.\.|\*--|o--|<--|<\.\.|--\|>|\.\.\|>|--\*|--o|-->|\.\.>|--|\.\.)\s*(?:"[^"]*"\s*)?(' + ID + r')')


def m_class(lines):
    g = G()
    for ln in lines:
        m = CREL.match(ln)
        if m:
            a, arr, b = m.groups()
            (g.edge(b, a) if arr.startswith(('<', '*', 'o')) else g.edge(a, b)); continue
        m = re.match(r'\s*class\s+(' + ID + r')(?:\s*\["?([^\]"]+)"?\])?', ln)
        if m:
            g.node(m.group(1), m.group(2))
    return g


def m_seq(lines):
    g = G()
    for ln in lines:
        m = re.match(r'\s*(?:participant|actor)\s+(.+?)(?:\s+as\s+(.+))?\s*$', ln)
        if m:
            g.node(m.group(1).strip(), m.group(2) or m.group(1)); continue
        m = re.match(r'\s*([^\s:>-][^:>]*?)\s*(--?>>|--?>|--?x|--?\))\s*[+-]?\s*([^:]+?)\s*:', ln)
        if m:
            g.edge(m.group(1).strip(), m.group(3).strip())
    return g


def m_c4(lines):
    g = G()
    for ln in lines:
        m = re.match(r'\s*(?:Person|System|Container|Component|SystemDb|ContainerDb|ComponentDb|SystemQueue|ContainerQueue|Node|Deployment_Node)\w*\(\s*(\w+)\s*,\s*"([^"]*)"', ln)
        if m and not re.match(r'\s*\w*Boundary', ln):
            g.node(m.group(1), m.group(2)); continue
        m = re.match(r'\s*(?:Bi)?Rel\w*\(\s*(\w+)\s*,\s*(\w+)', ln)
        if m:
            g.edge(m.group(1), m.group(2))
    return g


def mermaid(code):
    lines = [l for l in code.split('\n')]
    body = [l for l in lines if l.strip() and not l.strip().startswith('%%')]
    if body and body[0].strip() == '---':  # front matter
        k = next((i for i in range(1, len(body)) if body[i].strip() == '---'), 0); body = body[k + 1:]
    head = body[0].strip().split()[0] if body else ''
    f = {'flowchart': m_flow, 'graph': m_flow, 'block-beta': m_flow, 'erDiagram': m_er, 'classDiagram': m_class,
         'sequenceDiagram': m_seq}.get(head) or (m_c4 if head.startswith('C4') else None)
    return head, (f(body[1:]) if f else None)


# ---------------------------------------------------------------- PlantUML
PEL = re.compile(r'^\s*(actor|participant|boundary|control|entity|database|collections|queue|component|node|interface|class|abstract class|abstract|enum|usecase|rectangle|cloud|artifact|storage|frame|folder|agent|person|object|card|file|stack|hexagon|label|package|map|json)\s+(.+?)\s*(\{)?\s*$')
PARROW = r'((?:<\|?|\*|o|#|x|\}|\+)?[-.]+(?:\[[^\]]*\])?(?:(?:up|down|left|right|u|d|l|r)[-.]+)?(?:\[[^\]]*\])?[-.]*(?:\|?>|\*|o|#|x|\{|\+|>>|\\\\|//)?)'


def p_ref(tok, g, alias):
    tok = tok.strip()
    m = re.fullmatch(r'\[(.+)\]', tok) or re.fullmatch(r'\((.+)\)', tok)
    if m:
        lab = m.group(1).strip(); return g.node(alias.get(lab, lab), lab if lab not in alias else None)
    tok = tok.strip('"')
    return g.node(alias.get(tok, tok))


def plantuml(code):
    g, alias, kinds, containers = G(), {}, Counter(), set()
    lines = code.split('\n'); seq = False
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith(("'", 'skinparam', '@', 'title', 'note', 'end note', 'legend', 'hide', 'left to right', 'top to bottom', '!', 'autonumber', '==', '...', '|||', 'alt', 'else', 'opt', 'loop', 'group', 'end', 'activate', 'deactivate', 'return', 'header', 'footer', 'caption', '}', ')', 'ref', 'box', 'newpage', 'create')):
            continue
        m = PEL.match(s)
        if m:
            kind, rest, brace = m.groups(); kinds[kind] += 1
            if kind in ('actor', 'participant', 'boundary', 'control', 'entity', 'database', 'collections', 'queue'):
                seq = True
            r = re.sub(r'<<[^>]*>>|#\w+|\{.*$', '', rest).strip()
            ma = re.match(r'"([^"]+)"\s+as\s+(\S+)', r) or re.match(r'\[([^\]]+)\]\s+as\s+(\S+)', r) or re.match(r'\(([^)]+)\)\s+as\s+(\S+)', r) or re.match(r'(\S+)\s+as\s+"([^"]+)"', r)
            if ma:
                lab, al = ma.groups()
                if r.startswith(('"', '[', '(')):
                    alias[lab] = al; nid, lab_ = al, lab
                else:
                    alias[lab] = lab; nid, lab_ = lab, al
            else:
                lab_ = r.strip('"[]() '); nid = lab_
                if ' ' in lab_ and not r.startswith(('"', '[', '(')):
                    lab_ = lab_.split()[0]; nid = lab_
            if kind in ('package', 'frame', 'folder', 'rectangle', 'cloud', 'node') and brace:
                containers.add(nid); continue  # containers with a body are groups, not nodes
            g.node(nid, lab_); continue
        m = re.match(r'^(\[[^\]]+\]|\([^)]+\)|"[^"]+"|[\w.]+)\s*(?:"[^"]*"\s*)?' + PARROW + r'\s*(?:"[^"]*"\s*)?(\[[^\]]+\]|\([^)]+\)|"[^"]+"|[\w.]+)', s)
        if m:
            a_t, arr, b_t = m.groups()
            if not re.search(r'[-.]', arr):
                continue
            a, b = p_ref(a_t, g, alias), p_ref(b_t, g, alias)
            if a in containers or b in containers:
                pass
            left_head = re.match(r'^(<\|?|\*|o|#|x|\}|\+)', arr) and not re.search(r'(\|?>|>>)$', arr)
            (g.edge(b, a) if left_head else g.edge(a, b))
    for c in containers:  # drop container pseudo-nodes created only by arrows? keep if used in an edge
        pass
    return ('sequence' if seq else 'element'), g


def main(src_dir, out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True); stats = Counter(); rows = []
    for fn, kind in (('text_to_code_dataset_mmd_cleaned.parquet', 'mermaid'), ('text_to_code_dataset_uml_cleaned.parquet', 'plantuml')):
        for k, msgs in enumerate(pd.read_parquet(Path(src_dir) / fn)['messages']):
            desc = next(x['value'] for x in msgs if x['from'] == 'user'); code = next(x['value'] for x in msgs if x['from'] != 'user')
            code = re.sub(r'^```\w*\s*\n?', '', code.strip()); code = re.sub(r'\n?```\s*$', '', code)
            if kind == 'mermaid':
                typ, g = mermaid(code)
            else:
                typ, g = plantuml(code)
                if re.search(r'^\s*(start|stop)\s*$|^\s*:[^;]+;', code, re.M):
                    typ, g = 'activity', None
            ok = g is not None and len(g.order) >= 2 and len(g.edges) >= 1
            stats[(kind, typ, ok)] += 1
            if ok:
                rows.append(dict(id=f'm3_{kind}_{k:03d}', bench=kind, type=typ, description=desc, gold_dot=g.dot(),
                                 n_nodes=len(g.order), n_edges=len(g.edges), source_code=code))
    (out / 'm3_graph_gold.jsonl').write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n')
    print(json.dumps({f'{a}/{b}/{"kept" if c else "dropped"}': v for (a, b, c), v in sorted(stats.items())}, indent=1))
    print('kept', len(rows), Counter(r['bench'] for r in rows))


if __name__ == '__main__':
    main(*sys.argv[1:])
