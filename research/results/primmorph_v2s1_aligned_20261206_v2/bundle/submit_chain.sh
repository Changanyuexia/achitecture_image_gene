#!/bin/bash
# v2 stage 1 submission chain (prepared 2026-12-06; run ONLY after the gold branch decision passes).
# Arms: v2s1_full, v2s1_labels (same 879-source budget and same pools as r2 = the equal-budget plain ReST control,
# trainer identical to r2's restem_runner.py). Each SFT -> holdout100 + ext400 greedy (afterok). Hard-source N=16
# sampling from v2s1_full starts afterok on its SFT (stage-1 round-2 data). Caps: 2x3h SFT + 2x(1.75+5)h eval
# + 4x3h sampling = 31.5 A100h max (<= 40 A100h stage-1 approval); expected ~20-24h.
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS --quiet
f=$(sbatch --parsable sft_full.slurm); l=$(sbatch --parsable sft_labels.slurm)
ids="$f $l"
for m in full labels; do j=$([ $m = full ] && echo $f || echo $l)
  ids="$ids $(sbatch --parsable --dependency=afterok:$j eval_h100_$m.slurm) $(sbatch --parsable --dependency=afterok:$j eval_e400_$m.slurm)"; done
for sh in 0 1 2 3; do ids="$ids $(sbatch --parsable --dependency=afterok:$f hard_sample_$sh.slurm)"; done
echo "$ids" | tee submitted_jobs.txt
