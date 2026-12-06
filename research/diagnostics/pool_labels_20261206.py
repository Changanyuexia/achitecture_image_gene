"""CPU labels for a training pool run dir given as argv[1] (2026-12-06; generic copy of selector_labels_20261205): official Text2Arch Node/Edge F1 @ .5 of every sample
against its own reference DOT (training-split references only). Parallel; failures stay in the denominator.
Writes research/results/primmorph_selector_train_20261205_v1/labels.jsonl (one line per source).
"""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RUN = ROOT / 'research/results' / (sys.argv[1] if len(sys.argv) > 1 else 'primmorph_selector_train_20261205_v1')


def label(k):
    from research.diagnostics import mbr_select_dev40_20261205 as M
    from research.scripts.prepare_text2arch_manual_pilot import normalize_dot
    src = json.loads((RUN / 'train_sources_private.json').read_text())[k]
    p = RUN / 'remote_out/raw' / f'{k:04d}.json'
    rec = json.loads(p.read_text()) if p.exists() else dict(status='missing')
    out = dict(index=k, id=src['id'], status=rec.get('status'), samples=[])
    if rec.get('status') != 'ok':
        return out
    gold = normalize_dot(src['dot'].strip().strip('"'))
    for d in rec['drafts']:
        dot = M.dot_of(d['completion'])
        s = M.score(gold, dot)
        out['samples'].append(dict(parsable=dot is not None, node_f1=s['node_f1'], edge_f1=s['edge_f1'],
                                   logprob_mean=d['logprob_mean'], logprob_sum=d['logprob_sum'], tokens=d['tokens'],
                                   eos_complete=d['eos_complete']))
    return out


def main():
    target = RUN / 'labels.jsonl'
    if target.exists():
        raise FileExistsError(target)
    n = len(json.loads((RUN / 'train_sources_private.json').read_text()))
    with ProcessPoolExecutor(8) as ex, target.open('x') as f:
        for rec in ex.map(label, range(n), chunksize=4):
            f.write(json.dumps(rec) + '\n')
    rows = [json.loads(x) for x in target.read_text().splitlines()]
    print(json.dumps(dict(sources=len(rows), ok=sum(r['status'] == 'ok' for r in rows),
                          samples=sum(len(r['samples']) for r in rows),
                          parsable=sum(s['parsable'] for r in rows for s in r['samples']))))


if __name__ == '__main__':
    main()
