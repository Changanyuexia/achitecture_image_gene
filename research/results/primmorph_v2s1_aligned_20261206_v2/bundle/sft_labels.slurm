#!/bin/bash
#SBATCH --job-name=primmorph-v2s1-sft-labels
#SBATCH --account=ulsei11063
#SBATCH --partition=gpu_a100
#SBATCH --gpus=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=96G
#SBATCH --time=03:00:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=8
export TRITON_CACHE_DIR="$PWD/runtime_cache/$SLURM_JOB_ID/triton" TORCHINDUCTOR_CACHE_DIR="$PWD/runtime_cache/$SLURM_JOB_ID/inductor"
mkdir -p "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR"
PY=/projects/0/prjs1226/qmeng1/envs/arr1012/bin/python
exec $PY -u restem_runner.py --train train_sft_labels.json --out out_labels
