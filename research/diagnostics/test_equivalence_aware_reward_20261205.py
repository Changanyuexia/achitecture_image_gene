import unittest

from research.diagnostics import equivalence_aware_reward_20261205 as R

DESC = ('The Encoder maps the input image into a latent code. The latent code is passed to a '
        'Signed Distance Map (SDM) head and then to the Discriminator, which outputs a score.')
REQ = R.Requirements(entities=['Input Image', 'Encoder', 'Latent Code', 'SDM', 'Discriminator'],
                     relations=[('Input Image', 'Encoder'), ('Encoder', 'Latent Code'),
                                ('Latent Code', 'SDM'), ('SDM', 'Discriminator')],
                     description=DESC)
REF = R.Graph({'i': 'Input Image', 'e': 'Encoder', 'z': 'Latent Code', 's': 'SDM', 'd': 'Discriminator'},
              [('i', 'e'), ('e', 'z'), ('z', 's'), ('s', 'd')])


def score(g):
    return R.reward(REQ, g)['reward']


class Invariances(unittest.TestCase):
    def setUp(self):
        self.base = score(REF)

    def test_reference_is_max(self):
        self.assertAlmostEqual(self.base, 0.8)  # 0.6 relation + 0.2 entity, no penalties

    def test_alias_from_text(self):
        g = R.Graph(dict(REF.labels, s='Signed Distance Map Head'), REF.edges)
        self.assertAlmostEqual(score(g), self.base)

    def test_rename_ids(self):
        m = {'i': 'n1', 'e': 'n2', 'z': 'n3', 's': 'n4', 'd': 'n5'}
        g = R.Graph({m[k]: v for k, v in REF.labels.items()}, [(m[a], m[b]) for a, b in REF.edges])
        self.assertAlmostEqual(score(g), self.base)

    def test_split_entity(self):
        labels = dict(REF.labels); del labels['e']
        labels.update(e1='Encoder Stage 1', e2='Encoder Stage 2')
        edges = [('i', 'e1'), ('e1', 'e2'), ('e2', 'z'), ('z', 's'), ('s', 'd')]
        self.assertGreaterEqual(score(R.Graph(labels, edges)), self.base - 0.02)

    def test_merge_entities(self):
        labels = {'i': 'Input Image', 'ez': 'Encoder / Latent Code', 's': 'SDM', 'd': 'Discriminator'}
        edges = [('i', 'ez'), ('ez', 's'), ('s', 'd')]
        self.assertGreaterEqual(score(R.Graph(labels, edges)), self.base - 0.02)

    def test_edge_to_carrier_path(self):
        labels = dict(REF.labels, f='features')
        edges = [('i', 'e'), ('e', 'z'), ('z', 'f'), ('f', 's'), ('s', 'd')]
        self.assertGreaterEqual(score(R.Graph(labels, edges)), self.base - 0.02)


class Errors(unittest.TestCase):
    def setUp(self):
        self.base = score(REF)

    def test_missing_edge(self):
        self.assertLess(score(R.Graph(REF.labels, REF.edges[:-1])), self.base - 0.05)

    def test_reversed_edge(self):
        g = R.Graph(REF.labels, REF.edges[:-1] + [('d', 's')])
        out = R.reward(REQ, g)
        self.assertLess(out['reward'], self.base - 0.05)
        self.assertEqual(out['relations'][-1]['verdict'], 'reversed')

    def test_wrong_connection(self):
        g = R.Graph(REF.labels, [('i', 'e'), ('e', 'z'), ('z', 'd'), ('s', 'd')])
        self.assertLess(score(g), self.base - 0.05)

    def test_path_through_wrong_role_not_accepted(self):
        # SDM reached only via the Discriminator: Discriminator is downstream of SDM, not between z and SDM
        g = R.Graph(REF.labels, [('i', 'e'), ('e', 'z'), ('z', 'd'), ('d', 's')])
        out = R.reward(REQ, g)
        self.assertNotEqual(out['relations'][2]['verdict'], 'satisfied_path')

    def test_missing_entity(self):
        labels = dict(REF.labels); del labels['s']
        g = R.Graph(labels, [('i', 'e'), ('e', 'z'), ('z', 'd')])
        self.assertLess(score(g), self.base - 0.1)

    def test_hallucination(self):
        g = R.Graph(dict(REF.labels, q='Quantum Annealer'), REF.edges + [('d', 'q')])
        out = R.reward(REQ, g)
        self.assertEqual(out['hallucinated'], ['q'])
        self.assertLess(out['reward'], self.base)

    def test_direct_required(self):
        req = R.Requirements(REQ.entities, REQ.relations, DESC, direct={('Latent Code', 'SDM')})
        g = R.Graph(dict(REF.labels, f='features'), [('i', 'e'), ('e', 'z'), ('z', 'f'), ('f', 's'), ('s', 'd')])
        self.assertEqual(R.reward(req, g)['relations'][2]['verdict'], 'indirect_but_direct_required')


class Parsing(unittest.TestCase):
    def test_parse_dot_and_aliases(self):
        g = R.parse_dot('digraph { a [label="Signed Distance Map"]; b [label="Disc"]; subgraph cluster_x { a } a -> b }')
        self.assertEqual(g.labels, {'a': 'Signed Distance Map', 'b': 'Disc'})
        self.assertEqual(g.edges, [('a', 'b')])
        self.assertIn(('signed distance map', 'SDM'), R.text_aliases(DESC))
        self.assertIsNone(R.parse_dot('digraph { a -> }'))


if __name__ == '__main__':
    unittest.main()
