"""Representation-equivalence-aware, source-anchored structural reward (step 0, 2026-12-05).

Input: the source DESCRIPTION, a requirement set (entities + directed relations, each optionally with a
verbatim quote) and a draft graph (nodes with labels, directed edges). Output: a scalar reward plus a
per-requirement attribution. Legitimate representation differences are not penalised:
  * alias      -- token/acronym similarity, plus "Long Name (SHORT)" alias pairs read verbatim from the text;
  * split      -- one entity may map to several draft nodes;
  * merge      -- several entities may map to one draft node (relation counted as satisfied_merge);
  * edge->path -- a relation may be realised by a directed path whose intermediate nodes are carriers
                  (no requirement entity) or entities the requirement closure places between the endpoints.
Only text-confirmable errors are penalised: missing entity/relation, reversed relation, a draft edge that
contradicts the required order, and hallucinated nodes (no content word shared with the description).
Pure CPU, deterministic, no model calls. Thresholds are fixed a priori (TAU, DELTA, MAX_PATH).
"""
from collections import defaultdict, deque
from dataclasses import dataclass, field
import difflib
import json
import re
import subprocess
import unicodedata

TAU = 0.6          # entity->node similarity threshold
DELTA = 0.1        # a node is attributed to every entity within DELTA of its best entity score
MAX_PATH = 5       # maximum edges in an admissible relation path
WEIGHTS = dict(relation=0.6, entity=0.2, contradiction=0.1, hallucination=0.1)
STOP = {'the', 'a', 'an', 'of', 'and', 'for', 'to', 'with', 'in', 'on', 'by', 'is', 'are', 'from', 'into', 'as'}
GREEK = {'α': 'alpha', 'β': 'beta', 'γ': 'gamma', 'δ': 'delta', 'ε': 'epsilon', 'θ': 'theta', 'λ': 'lambda',
         'μ': 'mu', 'σ': 'sigma', 'φ': 'phi', 'ϕ': 'phi', 'ψ': 'psi', 'ω': 'omega', 'τ': 'tau', 'π': 'pi',
         'ρ': 'rho', 'η': 'eta', 'ξ': 'xi', 'ζ': 'zeta', 'κ': 'kappa', 'ν': 'nu', 'χ': 'chi'}


# ----------------------------------------------------------------------------------------- text utils
def tokens(text):
    text = ''.join(GREEK.get(c, c) for c in unicodedata.normalize('NFKC', str(text)))
    text = text.replace('\\n', ' ').replace('_', ' ')
    text = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', text)          # camelCase
    text = re.sub(r'(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])', ' ', text)
    out = [t for t in re.findall(r'[a-z0-9]+', text.lower()) if t not in STOP]
    return [t[:-1] if len(t) > 3 and t.endswith('s') and not t.endswith('ss') else t for t in out]


def acronym(toks):
    return ''.join(t[0] for t in toks if t)


def sim(a, b):
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    sa, sb = set(ta), set(tb)
    if sa == sb:
        return 1.0
    inter = len(sa & sb)
    score = 0.5 * inter / len(sa | sb) + 0.5 * inter / min(len(sa), len(sb))
    ja, jb = ''.join(ta), ''.join(tb)
    for short, long_ in ((ta, tb), (tb, ta)):            # acronym: "SDM" ~ "signed distance map"
        if len(short) == 1 and len(long_) >= 2 and short[0] == acronym(long_):
            score = max(score, 0.95)
    if len(ja) >= 4 and len(jb) >= 4:
        score = max(score, 0.9 * difflib.SequenceMatcher(None, ja, jb).ratio() - 0.1)
    return min(1.0, score)


def text_aliases(description):
    """Verbatim 'Long Name (SHORT)' / 'SHORT (Long Name)' pairs from the description."""
    pairs = []
    for m in re.finditer(r'((?:[A-Za-z0-9\-Ͱ-Ͽ]+\s){0,5}[A-Za-z0-9\-Ͱ-Ͽ]+)\s*\(([^()]{1,40})\)', description):
        left, right = m.group(1).strip(), m.group(2).strip()
        lt, rt = tokens(left), tokens(right)
        if not lt or not rt:
            continue
        # keep only the trailing words of `left` that the parenthetical abbreviates, when it is an acronym
        if len(rt) == 1 and len(rt[0]) >= 2:
            k = len(rt[0])
            if len(lt) >= k and acronym(lt[-k:]) == rt[0]:
                left = ' '.join(lt[-k:])
        pairs.append((left, right))
    return pairs


# ----------------------------------------------------------------------------------------- data
@dataclass
class Requirements:
    entities: list                       # names
    relations: list                      # (source_name, target_name)
    description: str = ''
    direct: set = field(default_factory=set)   # relations the text requires to be direct (edge, not path)

    def aliases(self):
        pairs = text_aliases(self.description)
        out = {}
        for e in self.entities:
            names = {e}
            for a, b in pairs:
                if sim(e, a) >= 0.8:
                    names.add(b)
                if sim(e, b) >= 0.8:
                    names.add(a)
            out[e] = sorted(names)
        return out


@dataclass
class Graph:
    labels: dict                         # node id -> label
    edges: list                          # (u, v)


def parse_dot(dot):
    """Graphviz-parsed nodes/edges (clusters ignored). Returns None if unparsable."""
    r = subprocess.run(['dot', '-Tjson0'], input=dot, capture_output=True, text=True, timeout=30)
    if r.returncode:
        return None
    g = json.loads(r.stdout)
    names, labels = {}, {}
    for o in g.get('objects', []):
        if 'nodes' in o:        # subgraph / cluster object
            continue
        lab = o.get('label', '')
        if lab in ('', '\\N'):
            lab = o['name']
        names[o['_gvid']] = o['name']
        labels[o['name']] = lab.replace('\\n', ' ').replace('\\l', ' ').replace('\n', ' ')
    edges = [(names[e['tail']], names[e['head']]) for e in g.get('edges', []) if e['tail'] in names and e['head'] in names]
    return Graph(labels, edges)


# ----------------------------------------------------------------------------------------- reward
def correspond(req, graph):
    alias = req.aliases()
    score = {(e, v): max(sim(a, lab) for a in alias[e] + [e]) for e in req.entities for v, lab in graph.labels.items()}
    node_ents = defaultdict(set)
    for v in graph.labels:
        best = max((score[e, v] for e in req.entities), default=0.0)
        if best >= TAU:
            vt = set(tokens(graph.labels[v]))
            node_ents[v] = {e for e in req.entities if score[e, v] >= max(TAU, best - DELTA)
                            or (score[e, v] >= TAU and set(tokens(e)) and set(tokens(e)) <= vt)}  # merged label
    ent_nodes = defaultdict(set)
    for v, es in node_ents.items():
        for e in es:
            ent_nodes[e].add(v)
    return ent_nodes, node_ents, score


def closure(relations):
    adj = defaultdict(set)
    for a, b in relations:
        adj[a].add(b)
    reach = {}
    for s in {a for a, _ in relations} | {b for _, b in relations}:
        seen, q = set(), deque([s])
        while q:
            x = q.popleft()
            for y in adj[x]:
                if y not in seen:
                    seen.add(y); q.append(y)
        reach[s] = seen
    return reach


def find_path(graph, starts, goals, admissible):
    adj = defaultdict(list)
    for u, v in graph.edges:
        adj[u].append(v)
    best = None
    for s in starts:
        q, prev = deque([(s, 0)]), {s: None}
        while q:
            x, d = q.popleft()
            if d >= MAX_PATH:
                continue
            for y in adj[x]:
                if y in prev:
                    continue
                prev[y] = x
                if y in goals:
                    path = [y]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    path = path[::-1]
                    if best is None or len(path) < len(best):
                        best = path
                    continue
                if admissible(y):
                    q.append((y, d + 1))
    return best


def relation_verdict(a, b, req, graph, ent_nodes, node_ents, reach):
    A, B = ent_nodes.get(a, set()), ent_nodes.get(b, set())
    if not A or not B:
        return dict(verdict='missing_endpoint', score=0.0, missing=[x for x, s in ((a, A), (b, B)) if not s])
    if A & B:
        return dict(verdict='satisfied_merge', score=1.0, nodes=sorted(A & B))

    def between(x, src, dst):
        es = node_ents.get(x, set())
        return all(e in (src, dst) or (e in reach.get(src, set()) and dst in reach.get(e, set())) for e in es)

    fwd = find_path(graph, A, B, lambda x: between(x, a, b))
    if fwd is not None:
        if len(fwd) == 2:
            return dict(verdict='satisfied_direct', score=1.0, path=fwd)
        if (a, b) in req.direct:
            return dict(verdict='indirect_but_direct_required', score=0.0, path=fwd)
        return dict(verdict='satisfied_path', score=1.0, path=fwd)  # no penalty unless text requires direct
    back = find_path(graph, B, A, lambda x: between(x, b, a))
    if back is not None:
        return dict(verdict='reversed', score=0.0, path=back)
    return dict(verdict='no_admissible_path', score=0.0)


def reward(req, graph):
    if graph is None:
        return dict(reward=0.0, status='unparsable', relations=[], entities={})
    ent_nodes, node_ents, _ = correspond(req, graph)
    reach = closure(req.relations)
    rels = []
    for a, b in req.relations:
        v = relation_verdict(a, b, req, graph, ent_nodes, node_ents, reach)
        rels.append(dict(source=a, target=b, **v))
    r_rel = sum(r['score'] for r in rels) / len(rels) if rels else 1.0
    r_ent = sum(bool(ent_nodes.get(e)) for e in req.entities) / len(req.entities) if req.entities else 1.0
    contradictions = []
    for u, v in graph.edges:
        for e1 in node_ents.get(u, ()):
            for e2 in node_ents.get(v, ()):
                if e1 != e2 and e1 in reach.get(e2, set()) and e2 not in reach.get(e1, set()):
                    contradictions.append((u, v, e1, e2))
    desc_tokens = set(tokens(req.description)) | {t for e in req.entities for t in tokens(e)}
    halluc = [v for v, lab in graph.labels.items()
              if v not in node_ents and tokens(lab) and not (set(tokens(lab)) & desc_tokens)]
    c_rate = len({(u, v) for u, v, *_ in contradictions}) / max(1, len(graph.edges))
    h_rate = len(halluc) / max(1, len(graph.labels))
    total = (WEIGHTS['relation'] * r_rel + WEIGHTS['entity'] * r_ent
             - WEIGHTS['contradiction'] * c_rate - WEIGHTS['hallucination'] * h_rate)
    return dict(reward=total, status='ok', relation_score=r_rel, entity_recall=r_ent,
                contradiction_rate=c_rate, hallucination_rate=h_rate, relations=rels,
                contradictions=contradictions, hallucinated=halluc,
                entities={e: sorted(ent_nodes.get(e, ())) for e in req.entities})
