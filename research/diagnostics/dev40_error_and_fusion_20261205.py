"""Error decomposition and free (CPU-only) pool-aggregation controls on the dev40 Qwen3-8B best-of-8 pool (2026-12-05).

Uses only the existing 320 cached samples (research/results/primmorph_bestofn_dev40_20261205_v1/remote_out/raw).
No generation, no API, no GPU. Rules below were fixed in this file before any of the new arms were scored.
Disclosure: aggregate dev40 scores of greedy/random/logprob/MBR/oracle were already seen in earlier rounds.

Part 1 -- error decomposition (official Text2Arch metric, label threshold .5, Hungarian node matching), for the
logprob_mean pick and the oracle pick of each source. Each reference edge that is missed (FN) is assigned to one of
  unparsable_or_empty  : picked sample unparsable (whole graph lost)
  missing_node         : an endpoint has no matched prediction and no prediction node with label similarity >= .3
  naming_granularity   : an endpoint has no match at .5 but some prediction node has similarity in [.3, .5)
                         (or was taken by another reference node in the one-to-one assignment)
  reversed             : both endpoints matched, the reverse mapped edge is predicted instead
  missing_edge         : both endpoints matched, neither direction predicted
Each predicted mapped edge that is not in the reference (FP) is
  reversed_fp          : its reverse is a reference edge
  self_loop_fp         : u == v
  hallucinated_edge    : otherwise
Predicted edges with an unmatched endpoint are invisible to the official metric and are counted separately
(unmapped_pred_edges). Duplicate predicted edges are counted (dup_pred_edges) but the official metric deduplicates.
Truncation: picked sample without EOS. Loss share = category count / (FN + FP) over all sources.

Part 2 -- arms (all choose/construct from parsable samples of one source; skeleton = logprob_mean pick):
  b1 lp_per_element : logprob_sum / (nodes + edges)   (argmax)
  b2 lp_per_edge    : logprob_sum / max(edges, 1)     (argmax)
  c  coverage_lp    : z(logprob_mean) + 1.0 * z(coverage); coverage = |E & labels_i| / |E| where E = normalized
                      node labels of any sample that occur as a substring of the normalized description (official
                      normalize_label); E empty -> coverage 0 for all. Also c0 coverage_only (argmax, tie -> lp).
  a  fusion_k{2,3,4}: node key = official normalize_label. Fused graph = skeleton nodes/edges UNION nodes with support
                      >= k samples UNION key-edges with support >= k whose endpoints are in the fused node set.
                      Skeleton keys that occur twice in the skeleton are ambiguous: edges of other samples touching
                      them are skipped. Pre-declared primary k = 3; k = 2 and 4 reported, not selected.
  d  skeleton_plus  : skeleton + key-edges with support > n_parsable / 2 whose both endpoint keys are unique skeleton
                      keys. No new nodes.
Paired bootstrap (10,000 resamples of sources, seed 20261205) of each arm minus logprob_mean, Node F1 and Edge F1.
"""
import json
import math
from pathlib import Path
import statistics
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

RUN = M.RUN
OUT = RUN / 'error_fusion_v1'
met = M.metric
nl = met.normalize_label


def graph(dot):
    g = met.parse_dot_content(dot) if dot else None
    if g is None:
        return None
    return dict(nodes=met.extract_node_info(g), edges=met.extract_edge_info(g))


def esc(s):
    return str(s).replace('\\"', '"').replace('"', '\\"')


def emit(nodes, edges):
    ids = {k: f'n{i}' for i, k in enumerate(nodes)}
    lines = ['digraph G {'] + [f'  {ids[k]} [label="{esc(lab)}"];' for k, lab in nodes.items()]
    lines += [f'  {ids[u]} -> {ids[v]};' for u, v in sorted(edges) if u in ids and v in ids]
    return '\n'.join(lines + ['}'])


def decompose(gold_g, pred_g, eos):
    c = Counter()
    gt_edges = set(gold_g['edges'])
    if pred_g is None or not pred_g['nodes']:
        c['unparsable_or_empty'] += len(gt_edges)
        return c
    if not eos:
        c['truncated_pick'] += 1
    m, ug, _ = met.find_best_node_matches(gold_g['nodes'], pred_g['nodes'], M.THR)
    p2g = {p: g for g, (p, _) in m.items()}
    mapped = set()
    allp = list(pred_g['edges'])
    c['dup_pred_edges'] += len(allp) - len(set(allp))
    for u, v in allp:
        if u in p2g and v in p2g:
            mapped.add((p2g[u], p2g[v]))
        else:
            c['unmapped_pred_edges'] += 1
    near = {g: max((met.calculate_label_similarity(gold_g['nodes'][g], lab) for lab in pred_g['nodes'].values()), default=0)
            for g in ug}
    for u, v in gt_edges:
        if (u, v) in mapped:
            c['tp'] += 1
            continue
        bad = [x for x in (u, v) if x not in m]
        if bad:
            c['naming_granularity' if any(near[x] >= .3 for x in bad) else 'missing_node'] += 1
        elif (v, u) in mapped:
            c['reversed'] += 1
        else:
            c['missing_edge'] += 1
    for u, v in mapped - gt_edges:
        c['reversed_fp' if (v, u) in gt_edges else 'self_loop_fp' if u == v else 'hallucinated_edge'] += 1
    return c


FN = ('unparsable_or_empty', 'missing_node', 'naming_granularity', 'reversed', 'missing_edge')
FP = ('reversed_fp', 'self_loop_fp', 'hallucinated_edge')


def keyed(g):
    keys = {i: nl(lab) for i, lab in g['nodes'].items()}
    return keys, {(keys[u], keys[v]) for u, v in g['edges']}


def fuse(gs, skel, k=None, majority=False):
    sk_keys, _ = keyed(gs[skel])
    cnt = Counter(sk_keys.values())
    unique = {kk for kk, n in cnt.items() if n == 1}
    nodes = {('s', i): lab for i, lab in gs[skel]['nodes'].items()}
    key_node = {sk_keys[i]: ('s', i) for i in gs[skel]['nodes'] if sk_keys[i] in unique}
    edges = {(('s', u), ('s', v)) for u, v in gs[skel]['edges']}
    node_sup, edge_sup, first_lab = Counter(), Counter(), {}
    for g in gs.values():
        keys, kedges = keyed(g)
        node_sup.update(set(keys.values())); edge_sup.update(kedges)
        for i, kk in keys.items():
            first_lab.setdefault(kk, g['nodes'][i])
    if not majority:
        for kk, n in node_sup.items():
            if n >= k and kk not in cnt and kk:
                key_node[kk] = ('n', kk); nodes[('n', kk)] = first_lab[kk]
    thr = (lambda n: n > len(gs) / 2) if majority else (lambda n: n >= k)
    for (a, b), n in edge_sup.items():
        if thr(n) and a in key_node and b in key_node:
            if majority and (key_node[a][0] != 's' or key_node[b][0] != 's'):
                continue
            edges.add((key_node[a], key_node[b]))
    return emit(nodes, edges)


def zs(xs):
    mu = sum(xs) / len(xs); sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / len(xs)) or 1.0
    return [(x - mu) / sd for x in xs]


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    rows = json.loads((RUN / 'selection_v1/rows.json').read_text())
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((RUN / 'bundle/inputs.json').read_text())
    arms = ('logprob_mean', 'lp_per_element', 'lp_per_edge', 'coverage_only', 'coverage_lp',
            'fusion_k2', 'fusion_k3', 'fusion_k4', 'skeleton_plus', 'oracle')
    out_rows, dec = [], {'logprob_mean': Counter(), 'oracle': Counter()}
    for k, inp in enumerate(inputs):
        row = rows[k]
        gold = normalize_dot(sources[inp['id']]['raw']['Dot code'].strip().strip('"'))
        gold_g = graph(gold)
        s_rec = json.loads((RUN / f'remote_out/raw/{k:02d}_sample.json').read_text())
        drafts = s_rec.get('drafts', []) if s_rec.get('status') == 'ok' else []
        dots = [M.dot_of(d['completion']) for d in drafts]
        gs = {i: graph(d) for i, d in enumerate(dots) if d is not None}
        gs = {i: g for i, g in gs.items() if g is not None}
        ok = sorted(gs)
        res = {}
        if ok:
            lp = {i: drafts[i]['logprob_mean'] for i in ok}
            skel = max(ok, key=lambda i: (lp[i], -i))
            assert skel == row['picks']['logprob_mean'], (k, skel, row['picks'])
            pick = dict(logprob_mean=skel, oracle=row['picks']['oracle'])
            pick['lp_per_element'] = max(ok, key=lambda i: (drafts[i]['logprob_sum'] / max(1, len(gs[i]['nodes']) + len(gs[i]['edges'])), -i))
            pick['lp_per_edge'] = max(ok, key=lambda i: (drafts[i]['logprob_sum'] / max(1, len(gs[i]['edges'])), -i))
            desc = nl(inp['description'])
            E = {kk for i in ok for kk in keyed(gs[i])[0].values() if kk and kk in desc}
            cov = {i: (len(E & set(keyed(gs[i])[0].values())) / len(E) if E else 0.0) for i in ok}
            pick['coverage_only'] = max(ok, key=lambda i: (cov[i], lp[i], -i))
            zc, zl = zs([cov[i] for i in ok]), zs([lp[i] for i in ok])
            comb = {i: zl[j] + 1.0 * zc[j] for j, i in enumerate(ok)}
            pick['coverage_lp'] = max(ok, key=lambda i: (comb[i], -i))
            for name, i in pick.items():
                res[name] = dict(row['sample_scores'][i], pick=i)
            for kk in (2, 3, 4):
                d = fuse(gs, skel, k=kk)
                res[f'fusion_k{kk}'] = dict(M.score(gold, d), n_edges=d.count('->'))
            d = fuse(gs, skel, majority=True)
            res['skeleton_plus'] = dict(M.score(gold, d), n_edges=d.count('->'))
            for name in ('logprob_mean', 'oracle'):
                i = pick[name]
                dec[name] += decompose(gold_g, gs[i], drafts[i]['eos_complete'])
        else:
            for name in arms:
                res[name] = dict(node_f1=0.0, edge_f1=0.0)
            for name in dec:
                dec[name] += decompose(gold_g, None, False)
        out_rows.append(dict(index=k, id=inp['id'], n_parsable=len(ok), gold_edges=len(set(gold_g['edges'])),
                             gold_nodes=len(gold_g['nodes']), **res))
        print(json.dumps(dict(k=k, **{a: round(res[a]['edge_f1'], 3) for a in arms})), flush=True)
    means = {a: {m: statistics.mean(r[a][m] for r in out_rows) for m in ('node_f1', 'edge_f1')} for a in arms}
    paired = {a: {m: M.boot([r[a][m] - r['logprob_mean'][m] for r in out_rows]) for m in ('node_f1', 'edge_f1')}
              for a in arms if a != 'logprob_mean'}
    decomposition = {}
    for name, c in dec.items():
        err = sum(c[x] for x in FN + FP)
        decomposition[name] = dict(counts=dict(c), errors=err,
                                   share={x: c[x] / err for x in FN + FP} if err else {})
    OUT.mkdir()
    (OUT / 'rows.json').write_text(json.dumps(out_rows, indent=1, default=float))
    (OUT / 'summary.json').write_text(json.dumps(dict(n=len(out_rows), means=means, paired_vs_logprob_mean=paired,
                                                      decomposition=decomposition), indent=1, default=float))
    print(json.dumps(dict(means=means, paired=paired, decomposition=decomposition), indent=1, default=float))


if __name__ == '__main__':
    main()
