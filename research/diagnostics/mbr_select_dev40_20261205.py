"""Selection over the Qwen3-8B best-of-8 pool on the 40 frozen development sources (2026-12-05). CPU only.

Selectors (no reference access; all choose among the same parsable samples, falling back to sample 0):
  greedy          -- the separate greedy draft (no selection baseline)
  random          -- expected score of a uniformly random parsable sample (analytic mean)
  logprob_mean    -- highest length-normalised log-probability
  logprob_sum     -- highest summed log-probability
  edgef1_mbr      -- MBR with the official Edge F1 (.5 label threshold) between samples (no equivalence handling)
  equiv_mbr       -- MBR with the equivalence-aware structural agreement (alias/split/merge/path invariant),
                     s(i,j) = mean(reward(req_j, G_i), reward(req_i, G_j)), req_x = labels+edges of sample x,
                     lexical correspondence (samples of one prompt share naming), description for hallucination test
  oracle          -- best sample by the reference (headroom only, not a method)
Evaluation: official Text2Arch graph_metrics Node F1 / Edge F1 at .5 against the official reference DOT.
Paired bootstrap (10,000 resamples of sources) for equiv_mbr minus each other selector. Pre-declared primary:
Edge F1 of equiv_mbr vs greedy, logprob_mean and edgef1_mbr.
"""
import importlib.util
import json
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import equivalence_aware_reward_20261205 as R  # noqa: E402
from research.diagnostics import evaluate_text2arch_checkpoint_pilot as previous  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

RUN = ROOT / 'research/results/primmorph_bestofn_dev40_20261205_v1'
SRC = ROOT / 'research/results/primmorph_requirement_eval_sources_20261205_v1/private_sources.json'
spec = importlib.util.spec_from_file_location('official_metric', previous.METRIC)
metric = importlib.util.module_from_spec(spec); spec.loader.exec_module(metric)
THR = .5


def dot_of(completion):
    try:
        d = previous.decode_transport(completion)
    except ValueError:
        return None
    return d if d and R.parse_dot(d) is not None else None


def score(gold, pred):
    if pred is None:
        return dict(node_f1=0.0, edge_f1=0.0)
    s = metric.calculate_graph_metrics(gold, pred, THR)
    return dict(node_f1=s['node_f1'], edge_f1=s['edge_f1']) if s else dict(node_f1=0.0, edge_f1=0.0)


def equiv_sim(gi, gj, desc):
    def one(a, b):
        req = R.Requirements(sorted(set(a.labels.values())), sorted({(a.labels[u], a.labels[v]) for u, v in a.edges if u != v}), desc)
        return R.reward(req, b)['reward']
    return 0.5 * (one(gj, gi) + one(gi, gj))


def boot(diffs, n=10000, seed=20261205):
    rng = random.Random(seed); k = len(diffs)
    means = sorted(sum(diffs[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return dict(mean=sum(diffs) / k, ci95=[means[int(.025 * n)], means[int(.975 * n) - 1]],
                wins=sum(d > 1e-9 for d in diffs), losses=sum(d < -1e-9 for d in diffs), ties=sum(abs(d) <= 1e-9 for d in diffs))


def main():
    out = RUN / 'selection_v1'
    if out.exists():
        raise FileExistsError(out)
    raw = RUN / 'remote_out/raw'
    sources = {r['id']: r for r in json.loads(SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((RUN / 'bundle/inputs.json').read_text())
    rows = []
    for k, inp in enumerate(inputs):
        src = sources[inp['id']]
        gold = normalize_dot(src['raw']['Dot code'].strip().strip('"'))
        desc = inp['description']
        g_rec = json.loads((raw / f'{k:02d}_greedy.json').read_text())
        s_rec = json.loads((raw / f'{k:02d}_sample.json').read_text())
        greedy_dot = dot_of(g_rec['drafts'][0]['completion']) if g_rec.get('status') == 'ok' else None
        samples = s_rec.get('drafts', []) if s_rec.get('status') == 'ok' else []
        dots = [dot_of(d['completion']) for d in samples]
        graphs = [R.parse_dot(d) if d else None for d in dots]
        ok = [i for i, d in enumerate(dots) if d is not None]
        scores = [score(gold, d) for d in dots]
        pick = {}
        if ok:
            pick['logprob_mean'] = max(ok, key=lambda i: (samples[i]['logprob_mean'], -i))
            pick['logprob_sum'] = max(ok, key=lambda i: (samples[i]['logprob_sum'], -i))
            ef = {i: statistics.mean(score(dots[j], dots[i])['edge_f1'] for j in ok if j != i) if len(ok) > 1 else 0.0 for i in ok}
            eq = {i: statistics.mean(equiv_sim(graphs[i], graphs[j], desc) for j in ok if j != i) if len(ok) > 1 else 0.0 for i in ok}
            pick['edgef1_mbr'] = max(ok, key=lambda i: (ef[i], -i))
            pick['equiv_mbr'] = max(ok, key=lambda i: (eq[i], -i))
            pick['oracle'] = max(ok, key=lambda i: (scores[i]['edge_f1'], scores[i]['node_f1'], -i))
        row = dict(index=k, id=inp['id'], difficulty=src['difficulty'], greedy_status=g_rec.get('status'),
                   sample_status=s_rec.get('status'), n_samples=len(samples), n_parsable=len(ok),
                   picks=pick, greedy=score(gold, greedy_dot), sample_scores=scores)
        for name in ('logprob_mean', 'logprob_sum', 'edgef1_mbr', 'equiv_mbr', 'oracle'):
            row[name] = scores[pick[name]] if name in pick else dict(node_f1=0.0, edge_f1=0.0)
        row['random'] = {m: (statistics.mean(scores[i][m] for i in ok) if ok else 0.0) for m in ('node_f1', 'edge_f1')}
        rows.append(row)
        print(json.dumps(dict(k=k, parsable=len(ok), greedy=row['greedy']['edge_f1'], equiv=row['equiv_mbr']['edge_f1'],
                              ef=row['edgef1_mbr']['edge_f1'], lp=row['logprob_mean']['edge_f1'])), flush=True)
    sel = ('greedy', 'random', 'logprob_mean', 'logprob_sum', 'edgef1_mbr', 'equiv_mbr', 'oracle')
    means = {s: {m: statistics.mean(r[s][m] for r in rows) for m in ('node_f1', 'edge_f1')} for s in sel}
    paired = {f'equiv_mbr-{s}': {m: boot([r['equiv_mbr'][m] - r[s][m] for r in rows]) for m in ('edge_f1', 'node_f1')}
              for s in sel if s not in ('equiv_mbr', 'oracle')}
    out.mkdir()
    (out / 'rows.json').write_text(json.dumps(rows, indent=1, default=float))
    summary = dict(n=len(rows), means=means, paired=paired,
                   parsable_samples=sum(r['n_parsable'] for r in rows), total_samples=sum(r['n_samples'] for r in rows),
                   greedy_failed=sum(r['greedy_status'] != 'ok' for r in rows),
                   boundary=('40 frozen development sources (Text2Arch newTest, locally unexposed; checkpoint membership '
                             'unverified for Qwen pretraining). Development split: selection rules fixed before scoring, '
                             'but this split is not the confirmation split. Official metric at .5.'))
    (out / 'summary.json').write_text(json.dumps(summary, indent=1, default=float))
    print(json.dumps(dict(means=means, paired=paired), indent=1))


if __name__ == '__main__':
    main()
