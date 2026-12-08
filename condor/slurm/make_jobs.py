"""Write slurm files + plan.tsv for (a) the 8B ablation wave and (b) the multi-base wave. Run on Snellius from the job dir.
Usage: make_jobs.py ablate|multibase"""
import json, sys
from pathlib import Path

S = '/scratch-shared/qmeng1'
C, R = f'{S}/primmorph_convsft_20261207_v1', f'{S}/primmorph_rag_fewshot_20261207_v1'
ZS = dict(h100=f'{S}/primmorph_rsi_holdout100_20261206_v1/inputs.json', e400=f'{S}/primmorph_rsi_holdout_ext400_20261206_v1/inputs.json',
          paged=f'{S}/primmorph_paged_zeroshot_20261207_v1/inputs.json')
CARDSHOT = dict(h100=f'{C}/fs_t2a_h100_card.json', e400=f'{C}/fs_t2a_e400_card.json', paged=f'{C}/fs_paged_card.json')
SHOT = dict(h100=f'{R}/fs_h100.json', e400=f'{R}/fs_e400.json', paged=f'{C}/fs_paged_test.json')
CARD = dict(h100=f'{C}/t2a_h100_card.json', e400=f'{C}/t2a_e400_card.json', paged=f'{C}/paged_card.json')
GFULL, GOLD_TRAIN, M1 = f'{S}/primmorph_goldsft_full_20261206_v1/out/adapter', f'{S}/primmorph_goldsft_full_20261206_v1/train_sft.json', f'{C}/runs/M1/adapter'
PY = '/projects/0/prjs1226/qmeng1/envs/arr1012/bin/python'
HUB = '/projects/0/prjs1226/.cache/hub'
SHARDS = dict(h100=1, e400=2, paged=3)
EVAL_T = dict(h100=1.25, e400=1.5, paged=2.5)  # hours for an 8B model on one A100 (M1 took .47/.96/.80 h)


def slurm(name, cmd, hours, part='gpu_a100', gpus=1, env=None, mem=96):
    h = int(hours); m = int(round((hours - h) * 60))
    ex = ' '.join(f'{k}={v}' for k, v in (env or {}).items())
    return f"""#!/bin/bash
#SBATCH --job-name={name}
#SBATCH --account=ulsei11063
#SBATCH --partition={part}
#SBATCH --gpus={gpus}
#SBATCH --cpus-per-task={8 * gpus}
#SBATCH --mem={mem * gpus}G
#SBATCH --time={h:02d}:{m:02d}:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=8 {ex}
export TRITON_CACHE_DIR="$PWD/runtime_cache/$SLURM_JOB_ID/triton" TORCHINDUCTOR_CACHE_DIR="$PWD/runtime_cache/$SLURM_JOB_ID/inductor"
mkdir -p "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR"
exec {PY} -u {cmd}
"""


plan = []


def add(name, cmd, hours, dep=None, **kw):
    Path(f'{name}.slurm').write_text(slurm(f'pm-{sys.argv[1][:2]}-{name}', cmd, hours, **kw))
    plan.append(dict(job=name, dep=dep or '', part=kw.get('part', 'gpu_a100'), gpus=kw.get('gpus', 1), hours=hours,
                     env=json.dumps(kw.get('env') or {}), cmd=cmd))


def evals(tag, inputs, adapter, dep=None, scale=1.0, **kw):
    for sp, n in SHARDS.items():
        for k in range(n):
            add(f'{tag}_{sp}_{k}', f'gen_runner.py {inputs[sp]} out/{tag}/{sp} {adapter} {k} {n}', round(EVAL_T[sp] * scale * 4) / 4, dep, **kw)


if sys.argv[1] == 'ablate':
    trains = {'A3': ('train_A3.json', GFULL, SHOT), 'A7': ('train_A7.json', GFULL, {s: f'A7_{s}.json' for s in SHARDS}),
              'A9a': ('train_A9a.json', GFULL, CARDSHOT), 'A9b': ('train_A9b.json', GFULL, CARDSHOT), 'A11': (f'{C}/train_M1.json', 'base', CARDSHOT)}
    for a, (tr, init, ev) in trains.items():
        add(f'train_{a}', f'sft_runner.py {tr} runs/{a} 1 {init}', 5.0)
        evals(a, ev, f'runs/{a}/adapter', dep=f'train_{a}')
    evals('A6', CARD, M1)
    evals('A8k1', {s: f'A8k1_{s}.json' for s in SHARDS}, M1)
    evals('A8k5', {s: f'A8k5_{s}.json' for s in SHARDS}, M1, scale=1.5)
    evals('A12', {s: f'A12_{s}.json' for s in SHARDS}, M1)
else:
    def snap(repo):
        return sorted(Path(f'{HUB}/models--{repo}/snapshots').iterdir())[-1]
    # base: (repo, partition, gold train h, condor train h, eval scale)
    BASES = {'q4b': ('Qwen--Qwen3-4B', 'gpu_a100', 12, 4, 1.0), 'llama8b': ('meta-llama--Llama-3.1-8B-Instruct', 'gpu_a100', 16, 5, 1.0),
             'ministral8b': ('mistralai--Ministral-8B-Instruct-2410', 'gpu_a100', 16, 5, 1.0),
             'q14b': ('Qwen--Qwen3-14B', 'gpu_h100', 16, 5, 1.0), 'q32b': ('Qwen--Qwen3-32B', 'gpu_h100', 36, 10, 2.0)}
    for b, (repo, part, tg, tc, sc) in BASES.items():
        env = dict(PM_MODEL=str(snap(repo)))
        add(f'{b}_gold', f'sft_runner.py {GOLD_TRAIN} runs/{b}/gold 1 base', tg, part=part, env=env)
        add(f'{b}_condor', f'sft_runner.py {C}/train_M1.json runs/{b}/condor 1 runs/{b}/gold/adapter', tc, dep=f'{b}_gold', part=part, env=env)
        evals(f'{b}_zs', ZS, 'base', part=part, env=env, scale=sc)
        evals(f'{b}_goldev', ZS, f'runs/{b}/gold/adapter', dep=f'{b}_gold', part=part, env=env, scale=sc)
        evals(f'{b}_condorev', CARDSHOT, f'runs/{b}/condor/adapter', dep=f'{b}_condor', part=part, env=env, scale=sc)
    # zero-shot only open baselines (no training): zero-shot + inference-time retrieval (shots, no card)
    ZB = {'llama70b': ('meta-llama--Llama-3.3-70B-Instruct', 'gpu_h100', 2, 2.0), 'glm32b': ('zai-org--GLM-4-32B-0414', 'gpu_h100', 1, 2.0),
          'phi4': ('microsoft--phi-4', 'gpu_a100', 1, 1.5), 'diagramagent': ('DiagramAgent--Code_Agent', 'gpu_a100', 1, 1.0)}
    for b, (repo, part, g, sc) in ZB.items():
        env = dict(PM_MODEL=str(snap(repo)), **({'PM_DEVICE_MAP': 'auto'} if g > 1 else {}))
        evals(f'{b}_zs', ZS, 'base', part=part, gpus=g, env=env, scale=sc)
        evals(f'{b}_rag', SHOT, 'base', part=part, gpus=g, env=env, scale=sc * 1.5)
    # Qwen3-32B also with retrieval at inference (rag) to pair with the other zero-shot baselines
    evals('q32b_rag', SHOT, 'base', part='gpu_h100', env=dict(PM_MODEL=str(snap('Qwen--Qwen3-32B'))), scale=3.0)
with open('plan.tsv', 'w') as f:
    f.write('job\tdep\tpartition\tgpus\thours\tenv\tcmd\n')
    for p in plan:
        f.write('\t'.join(str(p[k]) for k in ('job', 'dep', 'part', 'gpus', 'hours', 'env', 'cmd')) + '\n')
gpu_h = sum(p['hours'] * p['gpus'] * (1.5 if p['part'] == 'gpu_h100' else 1) for p in plan)
print(json.dumps(dict(jobs=len(plan), max_a100h_equiv_if_all_hit_timelimit=round(gpu_h, 1))))
