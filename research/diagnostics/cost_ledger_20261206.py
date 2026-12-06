"""Cost ledger for the PrimMorph-RSI line (2026-12-06). Pulls Elapsed for every listed Slurm job via sacct (1 GPU
each, so A100-hours = elapsed hours), adds sample/token counts from local artifacts, API cost from the spend
records known for this line. Re-run after every round; overwrites research/results/primmorph_rsi_cost_ledger/cost_ledger.json."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'research/results'
JOBS = [  # (job, round, stage, description)
    ('30219941', 'r0', 'eval', 'Qwen3-8B dev40 greedy + best-of-8'),
    ('30224108', 'r0', 'sample', 'Qwen3-8B pool, 800 train sources shard0'),
    ('30224109', 'r0', 'sample', 'Qwen3-8B pool, 800 train sources shard1'),
    ('30224432', 'aux', 'eval', 'entity-first v1 dev40'),
    ('30226412', 'aux', 'eval', 'union rescore dev40'),
    ('30226484', 'aux', 'eval', 'entity-first v2 dev40'),
    ('30227745', 'baseline', 'eval', 'Text2Arch checkpoint dev40 greedy + best-of-8'),
    ('30227897', 'aux', 'eval', 'Jev zero-training score dev40'),
    ('30229485', 'aux', 'train', 'pairwise selector 0.6B'),
    ('30229482', 'r1', 'train+eval', 'ReST-EM r1 LoRA SFT + dev40 eval'),
    ('30231402', 'r2', 'sample', 'r1 model pool 800 shard0'), ('30231403', 'r2', 'sample', 'r1 model pool 800 shard1'),
    ('30231404', 'r2', 'sample', 'r1 model pool 800 shard2'), ('30231405', 'r2', 'sample', 'r1 model pool 800 shard3'),
    ('30231419', 'r2', 'sample', 'r1 model pool ext1200 shard0'), ('30231420', 'r2', 'sample', 'r1 model pool ext1200 shard1'),
    ('30231421', 'r2', 'sample', 'r1 model pool ext1200 shard2'), ('30231422', 'r2', 'sample', 'r1 model pool ext1200 shard3'),
    ('30231423', 'r2', 'sample', 'r1 model pool ext1200 shard4'), ('30231424', 'r2', 'sample', 'r1 model pool ext1200 shard5'),
    ('30246366', 'baseline', 'train+eval', 'gold-reference LoRA SFT (2000 sources) + dev40 eval'),
    ('30246661', 'baseline', 'train+eval', 'gold-reference LoRA SFT (208 random sources) + dev40 eval'),
    ('30246662', 'baseline', 'train+eval', 'gold-reference LoRA SFT (879 sources matched to r2) + dev40 eval'),
    ('30246650', 'r2', 'train+eval', 'ReST-EM r2 LoRA SFT (879, from base) + dev40 eval'),
    ('30246651', 'r3dpo', 'train+eval', 'DPO on r2 policy (473 pairs) + dev40 eval'),
]
EXTRA = json.loads((R / 'primmorph_rsi_cost_ledger/extra_jobs.json').read_text()) if (R / 'primmorph_rsi_cost_ledger/extra_jobs.json').exists() else []
API_USD = {'equivalence/requirement API (2026-12-05)': 3.60}
_SPEND = Path(__file__).resolve().parents[2] / 'research/results/primmorph_zeroshot_api_20261206_v1/spend_ledger.jsonl'
if _SPEND.exists():  # zero-shot OpenRouter baselines (2026-12-06), summed from the per-call ledger
    API_USD['zero-shot API baselines (2026-12-06)'] = round(sum(json.loads(x).get('usd', 0.0) for x in _SPEND.read_text().splitlines() if x.strip()), 4)


def hours(t):
    if not t or t in ('00:00:00',):
        return 0.0
    d, _, hms = t.rpartition('-')
    h, m, s = (int(x) for x in hms.split(':'))
    return (int(d) if d else 0) * 24 + h + m / 60 + s / 3600


def main():
    jobs = JOBS + [tuple(x) for x in EXTRA]
    ids = ','.join(j[0] for j in jobs)
    out = subprocess.run(['ssh', '-o', 'BatchMode=yes', 'snellius', f'sacct -X -n -P -j {ids} -o JobID,State,Elapsed'],
                         capture_output=True, text=True, timeout=120).stdout
    st = {a: (b, c) for a, b, c in (line.split('|') for line in out.strip().splitlines())}
    rows, by = [], {}
    for j, rnd, stage, desc in jobs:
        state, el = st.get(j, ('unknown', ''))
        h = hours(el)
        rows.append(dict(job=j, round=rnd, stage=stage, description=desc, state=state, elapsed=el, a100_hours=round(h, 3)))
        k = f'{rnd}/{stage}'; by[k] = round(by.get(k, 0) + h, 3)
    led = dict(total_a100_hours=round(sum(r['a100_hours'] for r in rows), 3), by_round_stage=by, api_usd=API_USD,
               api_usd_total=sum(API_USD.values()), jobs=rows,
               note='1 A100 per job; elapsed wall = A100-hours. CPU labelling on the local Mac is not counted in GPU hours.')
    d = R / 'primmorph_rsi_cost_ledger'; d.mkdir(exist_ok=True)
    (d / 'cost_ledger.json').write_text(json.dumps(led, indent=1))
    print(json.dumps({k: v for k, v in led.items() if k != 'jobs'}, indent=1))


if __name__ == '__main__':
    main()
