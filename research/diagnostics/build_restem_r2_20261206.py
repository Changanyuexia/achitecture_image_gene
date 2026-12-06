"""ReST-EM round-2 SFT and DPO data (2026-12-06). Sources: round-0 pool (base model, 800 frozen sources),
round-2 pool (round-1 model, same 800) and ext1200 pool (round-1 model, 1200 further training-split sources).
SFT: per source, best sample over all pools by (Edge F1, Node F1, logprob_mean); keep if parsable, EOS-complete and
Edge F1 >= .5 (same threshold as round 1). DPO pairs: per source, chosen = that best sample, rejected = the worst
parsable-or-unparsable EOS-complete sample of the round-1-model pools with Edge F1 <= chosen - .3; one pair per source.
Training references are used only here (training split); dev40 untouched."""
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'research/results'
POOLS = [('r0', R / 'primmorph_selector_train_20261205_v1'), ('r2', R / 'primmorph_restem_r2pool_20261206_v1'),
         ('ext', R / 'primmorph_restem_ext1200_20261206_v1')]
OUT = R / 'primmorph_restem_r2_20261206_v1/bundle'
THR, GAP = 0.5, 0.3


def main():
    if (OUT / 'train_sft.json').exists():
        raise FileExistsError(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    per = {}
    stats = {}
    for name, run in POOLS:
        src = json.loads((run / 'train_sources_private.json').read_text())
        labels = [json.loads(x) for x in (run / 'labels.jsonl').read_text().splitlines()]
        stats[name] = dict(sources=len(labels), ok=sum(l['status'] == 'ok' for l in labels))
        for lab in labels:
            if lab['status'] != 'ok':
                continue
            rec = json.loads((run / f"remote_out/raw/{lab['index']:04d}.json").read_text())
            e = per.setdefault(lab['id'], dict(description=src[lab['index']]['description'], c=[]))
            for d, s in zip(rec['drafts'], lab['samples']):
                e['c'].append(dict(pool=name, text=d['completion'], parsable=s['parsable'], eos=s['eos_complete'],
                                   edge=s['edge_f1'], node=s['node_f1'], lp=s['logprob_mean'] or -1e9))
    sft, dpo = [], []
    for sid, e in per.items():
        good = [c for c in e['c'] if c['parsable'] and c['eos']]
        if not good:
            continue
        b = max(good, key=lambda c: (c['edge'], c['node'], c['lp']))
        if b['edge'] < THR:
            continue
        sft.append(dict(source=sid, description=e['description'], target=b['text'], edge_f1=b['edge'], pool=b['pool']))
        rej = [c for c in e['c'] if c['pool'] != 'r0' and c['eos'] and c['edge'] <= b['edge'] - GAP]
        if rej:
            w = min(rej, key=lambda c: (c['edge'], c['node'], -c['lp']))
            dpo.append(dict(source=sid, description=e['description'], chosen=b['text'], rejected=w['text'],
                            chosen_edge=b['edge'], rejected_edge=w['edge']))
    (OUT / 'train_sft.json').write_text(json.dumps(sft, ensure_ascii=False))
    (OUT / 'train_dpo.json').write_text(json.dumps(dpo, ensure_ascii=False))
    stats.update(sources_with_samples=len(per), sft=len(sft), dpo=len(dpo),
                 sft_mean_edge=statistics.mean(x['edge_f1'] for x in sft),
                 sft_by_pool={p: sum(x['pool'] == p for x in sft) for p, _ in POOLS})
    (OUT / 'data_stats.json').write_text(json.dumps(stats, indent=1)); print(stats)


if __name__ == '__main__':
    main()
