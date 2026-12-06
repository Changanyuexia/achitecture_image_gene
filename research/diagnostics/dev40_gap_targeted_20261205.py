"""Gap-targeted CPU-only repairs/selectors on the dev40 Qwen3-8B best-of-8 pool (2026-12-05, round 2).

Motivated by error_fusion_v1: loss = naming/granularity 46%, hallucinated edges 24%, missing edges 19%, missing nodes 8%.
Same 320 cached samples, no generation/API/GPU. Rules fixed in this file before scoring; all arms reported
(no selection among arms; 11 comparisons, no multiplicity correction -- treat single marginal CIs with caution).
Skeleton S = logprob_mean pick. key = official normalize_label. support(x) = number of parsable samples containing x.

  S0 reemit         : S re-serialized through the same emitter, labels unchanged (round-trip control)
Naming / label form (applied to S, structure unchanged):
  L1 first_line     : keep label text before the first line break (real or escaped \\n)
  L2 strip_paren    : delete parenthesised / bracketed segments, collapse spaces (keep original if result empty)
  L3 ground_desc    : if normalized label is not a substring of the normalized description, replace it by the
                      description word n-gram (1..6 words, not starting/ending with a stopword) with the highest
                      official calculate_label_similarity, when that similarity >= .7 (tie -> shorter, earlier)
  L4 L1+L2+L3       : applied in that order
Hallucinated edges / nodes (applied to S):
  E1 prune_edges    : drop S edges whose key-edge support < 2 (appears in no other sample)
  N1 prune_nodes    : drop S nodes whose key support < 2 AND whose key is not a substring of the description
                      (and their edges)
  C1 L4 + E1
Selection (choose one parsable sample):
  S1 literal_lp     : z(logprob_mean) + z(fraction of the sample's node keys that are description substrings)
  S2 size_consensus : z(logprob_mean) - z(|nodes_i - median nodes| + |edges_i - median edges|)
  S3 edge_support   : z(logprob_mean) + z(mean key-edge support of the sample's edges / n_parsable)
Paired bootstrap vs logprob_mean (10,000 resamples, seed 20261205). Output error_gap_v1/.
"""
import json
import re
from pathlib import Path
import statistics
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import dev40_error_and_fusion_20261205 as D  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

RUN = M.RUN
OUT = RUN / 'error_gap_v1'
met, nl = D.met, D.nl
STOP = set('a an the of and or to for in on with by from as at is are be this that which its their into via each then'.split())


def first_line(lab):
    return re.split(r'\n|\\n', str(lab))[0].strip() or str(lab)


def strip_paren(lab):
    s = re.sub(r'\s+', ' ', re.sub(r'\([^()]*\)|\[[^\[\]]*\]', ' ', str(lab))).strip()
    return s or str(lab)


def spans(desc):
    words = re.findall(r'[\w#^+\-/.]+', nl(desc))
    words = [w.strip('.') for w in words if w.strip('.')]
    out = []
    for n in range(1, 7):
        for i in range(len(words) - n + 1):
            seg = words[i:i + n]
            if seg[0] in STOP or seg[-1] in STOP:
                continue
            out.append(' '.join(seg))
    return list(dict.fromkeys(out))


def grounder(desc):
    ndesc, cand = nl(desc), spans(desc)

    def g(lab):
        k = nl(lab)
        if not k or k in ndesc:
            return lab
        best = max(cand, key=lambda s: (met.calculate_label_similarity(lab, s), -len(s)), default=None)
        if best is not None and met.calculate_label_similarity(lab, best) >= .7:
            return best
        return lab
    return g


def relabel(g, fn):
    return dict(nodes={i: fn(l) for i, l in g['nodes'].items()}, edges=list(g['edges']))


def emit_graph(g):
    nodes = {i: l for i, l in g['nodes'].items()}
    return D.emit(nodes, set(g['edges']))


def zs(xs):
    return D.zs(xs)


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    rows = json.loads((RUN / 'selection_v1/rows.json').read_text())
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((RUN / 'bundle/inputs.json').read_text())
    arms = ('logprob_mean', 'S0_reemit', 'L1_first_line', 'L2_strip_paren', 'L3_ground_desc', 'L4_all_labels', 'E1_prune_edges',
            'N1_prune_nodes', 'C1_labels_prune', 'S1_literal_lp', 'S2_size_consensus', 'S3_edge_support', 'oracle')
    out_rows = []
    for k, inp in enumerate(inputs):
        row = rows[k]
        gold = normalize_dot(sources[inp['id']]['raw']['Dot code'].strip().strip('"'))
        drafts = json.loads((RUN / f'remote_out/raw/{k:02d}_sample.json').read_text())['drafts']
        gs = {i: D.graph(M.dot_of(d['completion'])) for i, d in enumerate(drafts)}
        gs = {i: g for i, g in gs.items() if g is not None}
        ok = sorted(gs)
        lp = {i: drafts[i]['logprob_mean'] for i in ok}
        s = max(ok, key=lambda i: (lp[i], -i))
        assert s == row['picks']['logprob_mean']
        S = gs[s]
        desc, ndesc = inp['description'], nl(inp['description'])
        keys = {i: D.keyed(gs[i]) for i in ok}
        nsup = Counter(kk for i in ok for kk in set(keys[i][0].values()))
        esup = Counter(e for i in ok for e in keys[i][1])
        res = dict(logprob_mean=row['sample_scores'][s], oracle=row['sample_scores'][row['picks']['oracle']])
        gr = grounder(desc)
        all_fn = lambda l: gr(strip_paren(first_line(l)))  # noqa: E731
        for name, fn in (('S0_reemit', lambda l: l), ('L1_first_line', first_line), ('L2_strip_paren', strip_paren), ('L3_ground_desc', gr),
                         ('L4_all_labels', all_fn)):
            res[name] = M.score(gold, emit_graph(relabel(S, fn)))
        sk = keys[s][0]
        pruned = dict(nodes=S['nodes'], edges=[(u, v) for u, v in S['edges'] if esup[(sk[u], sk[v])] >= 2])
        res['E1_prune_edges'] = dict(M.score(gold, emit_graph(pruned)), dropped=len(S['edges']) - len(pruned['edges']))
        keep = {i for i in S['nodes'] if nsup[sk[i]] >= 2 or (sk[i] and sk[i] in ndesc)}
        pn = dict(nodes={i: l for i, l in S['nodes'].items() if i in keep}, edges=[(u, v) for u, v in S['edges'] if u in keep and v in keep])
        res['N1_prune_nodes'] = dict(M.score(gold, emit_graph(pn)), dropped=len(S['nodes']) - len(keep))
        res['C1_labels_prune'] = M.score(gold, emit_graph(relabel(pruned, all_fn)))
        zl = dict(zip(ok, zs([lp[i] for i in ok])))
        lit = [sum(1 for kk in keys[i][0].values() if kk and kk in ndesc) / max(1, len(keys[i][0])) for i in ok]
        mn, me = statistics.median(len(gs[i]['nodes']) for i in ok), statistics.median(len(set(gs[i]['edges'])) for i in ok)
        dev = [abs(len(gs[i]['nodes']) - mn) + abs(len(set(gs[i]['edges'])) - me) for i in ok]
        sup = [statistics.mean(esup[e] for e in keys[i][1]) / len(ok) if keys[i][1] else 0.0 for i in ok]
        for name, feat, sign in (('S1_literal_lp', lit, 1), ('S2_size_consensus', dev, -1), ('S3_edge_support', sup, 1)):
            zf = dict(zip(ok, zs(feat)))
            p = max(ok, key=lambda i: (zl[i] + sign * zf[i], -i))
            res[name] = dict(row['sample_scores'][p], pick=p)
        out_rows.append(dict(index=k, id=inp['id'], **res))
        print(json.dumps(dict(k=k, **{a: round(res[a]['edge_f1'], 3) for a in arms})), flush=True)
    means = {a: {m: statistics.mean(r[a][m] for r in out_rows) for m in ('node_f1', 'edge_f1')} for a in arms}
    paired = {a: {m: M.boot([r[a][m] - r['logprob_mean'][m] for r in out_rows]) for m in ('node_f1', 'edge_f1')}
              for a in arms if a != 'logprob_mean'}
    OUT.mkdir()
    (OUT / 'rows.json').write_text(json.dumps(out_rows, indent=1, default=float))
    (OUT / 'summary.json').write_text(json.dumps(dict(n=len(out_rows), means=means, paired_vs_logprob_mean=paired), indent=1, default=float))
    for a in arms:
        p = paired.get(a)
        f = lambda x: '%+.3f [%+.3f,%+.3f] %d/%d/%d' % (x['mean'], *x['ci95'], x['wins'], x['losses'], x['ties'])  # noqa: E731
        print(a, '%.3f %.3f' % (means[a]['node_f1'], means[a]['edge_f1']), f(p['node_f1']) if p else '', '|', f(p['edge_f1']) if p else '')


if __name__ == '__main__':
    main()
