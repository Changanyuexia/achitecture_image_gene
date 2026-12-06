"""Build ReST-EM round-1 SFT data (2026-12-05). For each training source with an ok pool: the best sample by
(Edge F1, Node F1, logprob_mean) against the TRAINING reference; keep it only if parsable, EOS-complete and
Edge F1 >= .5 (threshold fixed before looking at the label distribution). Target = the raw completion text."""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / 'research/results/primmorph_selector_train_20261205_v1'
OUT = ROOT / 'research/results/primmorph_restem_r1_20261205_v1/bundle/train_sft.json'
THR = 0.5


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    src = json.loads((RUN / 'train_sources_private.json').read_text())
    labels = [json.loads(x) for x in (RUN / 'labels.jsonl').read_text().splitlines()]
    data, best_all = [], []
    for lab in labels:
        if lab['status'] != 'ok':
            continue
        rec = json.loads((RUN / f"remote_out/raw/{lab['index']:04d}.json").read_text())
        cand = [(s['edge_f1'], s['node_f1'], s['logprob_mean'], j) for j, s in enumerate(lab['samples']) if s['parsable'] and s['eos_complete']]
        if not cand:
            best_all.append(0.0); continue
        e, n, _, j = max(cand)
        best_all.append(e)
        if e >= THR:
            data.append(dict(source=lab['id'], description=src[lab['index']]['description'], target=rec['drafts'][j]['completion'],
                             edge_f1=e, node_f1=n))
    OUT.write_text(json.dumps(data, ensure_ascii=False))
    stats = dict(ok_sources=sum(l['status'] == 'ok' for l in labels), kept=len(data), threshold=THR,
                 mean_best_edge=statistics.mean(best_all), kept_mean_edge=statistics.mean(d['edge_f1'] for d in data) if data else 0)
    (OUT.parent / 'train_sft_stats.json').write_text(json.dumps(stats, indent=1)); print(stats)


if __name__ == '__main__':
    main()
