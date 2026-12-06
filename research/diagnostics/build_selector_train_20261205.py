"""Build bundle/train.json for the selector (2026-12-05). Parsable samples only; split by sha256(source id): last hex
digit in 0..e -> train, f -> val (about 1/16 val). Skipped/failed sources stay counted in stats, not in the file."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.diagnostics import mbr_select_dev40_20261205 as M  # noqa: E402

RUN = ROOT / 'research/results/primmorph_selector_train_20261205_v1'


def main():
    target = RUN / 'bundle/train.json'
    if target.exists():
        raise FileExistsError(target)
    src = json.loads((RUN / 'train_sources_private.json').read_text())
    labels = [json.loads(x) for x in (RUN / 'labels.jsonl').read_text().splitlines()]
    out, stats = [], dict(sources=len(labels), status={}, used=0, cands=0)
    for lab in labels:
        stats['status'][lab['status']] = stats['status'].get(lab['status'], 0) + 1
        if lab['status'] != 'ok':
            continue
        rec = json.loads((RUN / f"remote_out/raw/{lab['index']:04d}.json").read_text())
        cands = []
        for d, s in zip(rec['drafts'], lab['samples']):
            if s['parsable']:
                cands.append(dict(dot=M.dot_of(d['completion']), logprob_mean=s['logprob_mean'], edge_f1=s['edge_f1']))
        if not cands:
            continue
        split = 'val' if hashlib.sha256(lab['id'].encode()).hexdigest()[-1] == 'f' else 'train'
        out.append(dict(source=lab['id'], split=split, description=src[lab['index']]['description'], cands=cands))
        stats['used'] += 1; stats['cands'] += len(cands)
    stats['train'] = sum(s['split'] == 'train' for s in out); stats['val'] = sum(s['split'] == 'val' for s in out)
    stats['val_oracle_edge'] = sum(max(c['edge_f1'] for c in s['cands']) for s in out if s['split'] == 'val') / max(1, stats['val'])
    stats['val_lp_edge'] = sum(max(s['cands'], key=lambda c: c['logprob_mean'])['edge_f1'] for s in out if s['split'] == 'val') / max(1, stats['val'])
    target.write_text(json.dumps(out, ensure_ascii=False))
    (RUN / 'train_build_stats.json').write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats))


if __name__ == '__main__':
    main()
