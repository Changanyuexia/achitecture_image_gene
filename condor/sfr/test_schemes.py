import random, itertools, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import schemes as S
import m3_to_graph as M3

DOT = '''digraph G {
  a [label="Input Image"]; b [label="Feature Extractor"]; c [label="RPN"]; d [label="RoI Head"]; e [label="Loss"];
  a -> b; b -> c; b -> d [label="features"]; c -> d; d -> e;
}'''

def g0():
    return S.from_dot(DOT)

def test_from_dot():
    g = g0(); assert len(g.nodes) == 5 and len(g.edges) == 5 and g.nodes['a'] == 'Input Image'
    assert ('b', 'd', 'features') in g.edges

def test_roundtrip_all_syntaxes():
    g = g0()
    for syn in ('dot', 'mermaid', 'plantuml'):
        code = S.EMIT[syn](g); h = S.PARSE[syn](code)
        assert S.is_iso(g, h), syn
        assert S.detect_syntax(code) == syn

def test_m3_parser_agrees():  # independent parser from the M3 benchmark conversion
    g = g0()
    mg = M3.mermaid(S.to_mermaid(g)); mg = mg[-1] if isinstance(mg, tuple) else mg; assert len(mg.order) == 5 and len(mg.edges) == 5
    pg = M3.plantuml(S.to_plantuml(g)); pg = pg[-1] if isinstance(pg, tuple) else pg; assert len(pg.order) == 5 and len(pg.edges) == 5

def test_naming():
    g = g0()
    assert S.naming(g, 'snake').nodes['a'] == 'input_image'
    assert S.naming(g, 'camel').nodes['b'] == 'featureExtractor'
    assert S.naming(g, 'upper').nodes['c'] == 'RPN'
    assert S.naming(g, 'title').nodes['d'] == 'Roi Head' and S.naming(g, 'snake').nodes['d'] == 'roi_head'

def test_direction_involution():
    g = g0(); r = S.direction(g, 'reverse')
    assert ('b', 'a', None) in r.edges and S.is_iso(S.direction(r, 'reverse'), g)

def test_gateway_insert():
    g = g0(); h = S.gateway(g, 'insert')
    labs = list(h.nodes.values()); assert labs.count('split') == 1 and labs.count('merge') == 1
    assert len(h.edges) == len(g.edges) + 2
    hn = h.nx(); sp = [n for n, l in h.nodes.items() if l == 'split'][0]
    assert hn.in_degree(sp) == 1 and hn.out_degree(sp) == 2

def test_chain_merge():
    g = S.Graph({'x': 'A', 'y': 'B', 'z': 'C', 'w': 'D'}, [('x', 'y', None), ('y', 'z', None), ('z', 'w', None)])
    h = S.chain(g, 'merge'); assert list(h.nodes.values()) == ['A / B / C / D'] and h.edges == []
    g2 = g0(); h2 = S.chain(g2, 'merge')  # d -> e is the only mergeable link (out(d)=1,in(e)=1); a->b too
    assert 'Input Image / Feature Extractor' in h2.nodes.values() and 'RoI Head / Loss' in h2.nodes.values()
    assert len(h2.nodes) == 3

def test_chain_keeps_labelled_edges():
    g = S.Graph({'x': 'A', 'y': 'B'}, [('x', 'y', 'calls')])
    assert S.is_iso(S.chain(g, 'merge'), g)

def test_chain_cycle_safe():
    g = S.Graph({'x': 'A', 'y': 'B'}, [('x', 'y', None), ('y', 'x', None)])
    h = S.chain(g, 'merge'); assert len(h.nodes) >= 1

def test_edgelabel_node():
    g = g0(); h = S.edgelabel(g, 'node')
    assert 'features' in h.nodes.values() and all(l is None for _, _, l in h.edges) and len(h.edges) == 6

def test_compose_all_and_parse_back():
    g = g0(); rng = random.Random(0)
    for _ in range(200):
        s = S.sample_scheme(rng); out = S.render(g, s)
        syn, h = S.parse_output(out)
        assert syn == s['syntax'] and S.is_iso(h, S.apply(g, s)), s

def test_iso_detects_change():
    g = g0()
    assert not S.is_iso(g, S.direction(g, 'reverse')) and not S.is_iso(g, S.gateway(g, 'insert'))
    assert not S.is_iso(g, S.naming(g, 'snake')) and S.is_iso(g, S.apply(g, {}))

def test_applicable():
    g = g0()
    assert S.applicable(g, {'direction': 'reverse'})
    line = S.Graph({'x': 'a', 'y': 'b'}, [('x', 'y', None)])
    assert not S.applicable(line, {'gateway': 'insert'}) and not S.applicable(line, {'edgelabel': 'node'})

def test_real_references():
    p = Path(os.environ.get('PAGED_TEST_DOT', 'paged_test_dot.jsonl'))
    if not p.exists():
        return
    rows = [json.loads(l) for l in p.read_text().splitlines()[:200] if l.strip()]
    rng = random.Random(1); ok = 0
    for r in rows:
        g = S.from_dot(r['reference_dot'])
        assert len(g.nodes) > 0
        s = S.sample_scheme(rng); syn, h = S.parse_output(S.render(g, s))
        ok += S.is_iso(h, S.apply(g, s))
    assert ok == len(rows), ok
