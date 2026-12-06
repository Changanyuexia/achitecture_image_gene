"""Re-score existing cached outputs with the official README script (text_metrics.py @.5) next to our previous
graph_metrics.py scoring (2026-12-06). CPU only, no generation. Picks are unchanged (greedy; logprob_mean pick by the
same rule as before). Prediction text = shared transport decoder output (M.dot_of); when it fails, the raw completion
is passed through the official extract_dot_code, exactly as the official inference script would save it.
Usage: rescore_official_textmetrics_20261206.py   (writes research/results/primmorph_official_rescore_20261206_v1)"""
import importlib.util
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402
from research.diagnostics import official_text2arch_eval_20261206 as O  # noqa: E402
from research.diagnostics import evaluate_text2arch_checkpoint_pilot as previous  # noqa: E402
from research.scripts.prepare_text2arch_manual_pilot import normalize_dot  # noqa: E402

OUT = ROOT / 'research/results/primmorph_official_rescore_20261206_v1'
R = ROOT / 'research/results'
POOLS = {
    'qwen3_8b_base': R / 'primmorph_bestofn_dev40_20261205_v1/remote_out/raw',
    'text2arch_ckpt': R / 'primmorph_sota_text2arch_dev40_20261205_v1/remote_out/raw',
    'restem_r1': R / 'primmorph_restem_r1_20261205_v1/remote_out/raw',
}
HOLD = R / 'primmorph_rsi_holdout100_20261206_v1'


def official_extract():
    spec = importlib.util.spec_from_file_location('infer_src', ROOT / 'research/external_repos/text2arch_official_20261111/model/infer_instruct.py')
    src = spec.loader.get_data(spec.origin).decode()
    import ast
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'extract_dot_code')
    ns = {'logger': type('L', (), {'warning': staticmethod(lambda *a, **k: None)})}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), 'extract', 'exec'), ns)
    return ns['extract_dot_code']


EXTRACT = official_extract()


def pred_text(completion):
    d = M.dot_of(completion)
    if d is not None:
        return d
    try:
        raw = previous.decode_transport(completion)
    except ValueError:
        raw = completion
    return EXTRACT(raw or '').strip()


def both(gold, completion):
    ours = M.score(gold, M.dot_of(completion)) if completion is not None else dict(node_f1=0.0, edge_f1=0.0)
    off = O.item(gold, pred_text(completion)) if completion is not None else dict(status='pred_empty')
    return ours, off


def summarize(name, ours_rows, off_rows):
    return dict(name=name, n=len(ours_rows),
                graph_metrics_strict={m: statistics.mean(r[m] for r in ours_rows) for m in ('node_f1', 'edge_f1')},
                official_text_metrics=O.aggregate(off_rows))


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    sources = {r['id']: r for r in json.loads(M.SRC.read_text()) if r['split'] == 'development'}
    inputs = json.loads((M.RUN / 'bundle/inputs.json').read_text())
    results, per_item = [], {}
    for pool, raw in POOLS.items():
        acc = {'greedy': ([], []), 'logprob_mean_pick': ([], [])}
        for k, inp in enumerate(inputs):
            gold = normalize_dot(sources[inp['id']]['raw']['Dot code'].strip().strip('"'))
            g = json.loads((raw / f'{k:02d}_greedy.json').read_text()) if (raw / f'{k:02d}_greedy.json').exists() else {}
            s = json.loads((raw / f'{k:02d}_sample.json').read_text()) if (raw / f'{k:02d}_sample.json').exists() else {}
            gc = g['drafts'][0]['completion'] if g.get('status') == 'ok' and g.get('drafts') else None
            o, f = both(gold, gc); acc['greedy'][0].append(o); acc['greedy'][1].append(f)
            drafts = s.get('drafts', []) if s.get('status') == 'ok' else []
            ok = [i for i, d in enumerate(drafts) if M.dot_of(d['completion']) is not None]
            pc = drafts[max(ok, key=lambda i: (drafts[i]['logprob_mean'], -i))]['completion'] if ok else None
            o, f = both(gold, pc); acc['logprob_mean_pick'][0].append(o); acc['logprob_mean_pick'][1].append(f)
        for arm, (a, b) in acc.items():
            results.append(dict(set='dev40', pool=pool, arm=arm, **summarize(f'{pool}/{arm}', a, b)))
            per_item[f'dev40/{pool}/{arm}'] = dict(ours=a, official=b)
    hsrc = json.loads((HOLD / 'holdout_private.json').read_text())
    for name in ('r0', 'r1'):
        a, b = [], []
        for k, s in enumerate(hsrc):
            p = HOLD / 'remote_out' / name / f'{k:03d}.json'
            c = json.loads(p.read_text())['completion'] if p.exists() else None
            o, f = both(normalize_dot(s['dot'].strip().strip('"')), c); a.append(o); b.append(f)
        results.append(dict(set='holdout100', pool=name, arm='greedy', **summarize(f'holdout/{name}', a, b)))
        per_item[f'holdout100/{name}/greedy'] = dict(ours=a, official=b)
    OUT.mkdir(parents=True)
    (OUT / 'summary.json').write_text(json.dumps(results, indent=1, default=float))
    (OUT / 'per_item.json').write_text(json.dumps(per_item, default=float))
    for r in results:
        sk, z = r['official_text_metrics']['skip_failures_official_default'], r['official_text_metrics']['zero_on_error']
        print(f"{r['set']:10s} {r['pool']:15s} {r['arm']:18s} ours N/E {r['graph_metrics_strict']['node_f1']:.3f}/{r['graph_metrics_strict']['edge_f1']:.3f} | "
              f"official(skip,n={sk['n']}) N {sk['node_f1']:.3f} E-F1 {sk['edge_f1']:.3f} E-F1(means) {sk['edge_f1_of_means']:.3f} P {sk['edge_p']:.3f} R {sk['edge_r']:.3f} | "
              f"official(zero) N {z['node_f1']:.3f} E {z['edge_f1']:.3f} | {r['official_text_metrics']['status']}")


if __name__ == '__main__':
    main()
