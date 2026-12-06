#!/bin/bash
#SBATCH --job-name=primmorph-gfull-h100
#SBATCH --account=ulsei11063
#SBATCH --partition=gpu_a100
#SBATCH --gpus=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=01:45:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=8
export TRITON_CACHE_DIR="$PWD/runtime_cache/$SLURM_JOB_ID/triton" TORCHINDUCTOR_CACHE_DIR="$PWD/runtime_cache/$SLURM_JOB_ID/inductor"
mkdir -p "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR"
exec /projects/0/prjs1226/qmeng1/envs/arr1012/bin/python -u resume_greedy_runner.py /scratch-shared/qmeng1/primmorph_rsi_holdout100_20261206_v1/inputs.json /scratch-shared/qmeng1/primmorph_rsi_holdout100_20261206_v1/out gfull=/scratch-shared/qmeng1/primmorph_goldsft_full_20261206_v1/out/adapter
