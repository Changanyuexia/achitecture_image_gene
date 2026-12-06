"""Score the closed/open zero-shot API baselines (zeroshot_api_baselines_20261206) on holdout100 and dev40 with the
canonical strict scorer (tau .5, unparsable = 0), plus Qwen3-8B r0/r2 greedy on holdout100 for reference, paired
bootstrap vs r0 on holdout100, and cost per 1000 items from spend_ledger.jsonl. CPU only.
Writes research/results/primmorph_zeroshot_api_20261206_v1/scores_canonical_v1.json."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import edge_f1_canonical_20261206 as C  # noqa: E402
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

R = ROOT / 'research/results'
OUT = R / 'primmorph_zeroshot_api_20261206_v1'
H = R / 'primmorph_rsi_holdout100_20261206_v1'


def golds(which):
    if which == 'holdout100':
        return [normalize_dot(s['dot'].strip().strip('"')) for s in json.loads((H / 'holdout_private.json').read_text())]
    src = {r['id']: r for r in json.loads(M.SRC.read_text())}
    inp = json.loads((M.RUN / 'bundle/inputs.json').read_text())
    return [normalize_dot(src[r['id']]['raw']['Dot code'].strip().strip('"')) for r in inp]


def arm_scores(gs, d):
    rows = []
    for k, g in enumerate(gs):
        p = d / f'{k:03d}.json'
        rec = json.loads(p.read_text()) if p.exists() else None
        pred = M.dot_of(rec['completion']) if rec and rec.get('completion') else None
        rows.append(C.score(g, pred, 'canonical'))
    return rows


def main():
    led = [json.loads(x) for x in (OUT / 'spend_ledger.jsonl').read_text().splitlines() if x.strip()]
    res = dict(sets={}, cost={})
    for m in sorted({x['model'] for x in led}):
        e = [x for x in led if x['model'] == m and x['status'] == 'ok']
        res['cost'][m] = dict(calls=len(e), usd=sum(x['usd'] for x in e), usd_per_1000=1000 * sum(x['usd'] for x in e) / max(1, len(e)),
                             mean_completion_tokens=statistics.mean(x['completion_tokens'] or 0 for x in e) if e else None)
    base = {}
    for which in ('holdout100', 'dev40'):
        gs = golds(which)
        arms = {p.name: p for p in sorted((OUT / which).iterdir()) if p.is_dir()}
        if which == 'holdout100':
            for a in ('r0', 'r2'):
                arms['qwen3-8b_' + a] = H / 'remote_out' / a
        out = {}
        for name, d in arms.items():
            rows = arm_scores(gs, d)
            n_written = len(list(d.glob('[0-9][0-9][0-9].json')))
            agg = C.aggregate(rows, 'strict'); agg['written'] = n_written
            out[name] = agg
            if which == 'holdout100':
                base[name] = rows
            print(which, name, 'n', agg['n'], 'written', n_written, 'edge %.3f node %.3f fail %.2f' % (agg['edge_f1'], agg['node_f1'], agg['format_fail_rate']), flush=True)
        res['sets'][which] = out
    r0 = base['qwen3-8b_r0']
    res['vs_r0_holdout100'] = {}
    for name, rows in base.items():
        if name == 'qwen3-8b_r0':
            continue
        diffs = [a['strict']['edge_f1'] - b['strict']['edge_f1'] for a, b in zip(rows, r0) if a['status'] != 'gt_unparsable']
        res['vs_r0_holdout100'][name] = M.boot(diffs)
    (OUT / 'scores_canonical_v1.json').write_text(json.dumps(res, indent=1))
    print(json.dumps(dict(cost=res['cost'], vs_r0={k: (round(v['mean'], 3), [round(x, 3) for x in v['ci95']]) for k, v in res['vs_r0_holdout100'].items()}), indent=1))


if __name__ == '__main__':
    main()
