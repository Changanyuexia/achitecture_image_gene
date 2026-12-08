# CONDOR: convention-conditioned multi-domain SFT for text-to-diagram generation

CONDOR trains one LoRA adapter that writes Graphviz DOT for **several diagram datasets whose drawing conventions differ**
(e.g. Text2Arch architecture diagrams vs. PAGED business-process graphs). Plain multi-domain SFT mixes the conventions and
loses on each dataset. CONDOR conditions every training and test prompt on the convention of the target dataset in two ways:

1. **Convention card**: a short written statement of the dataset's drawing rules (granularity, START/END, no gateway
   nodes, ...). See `CARDS` in `data/add_cards.py`.
2. **Convention examples**: the top-3 TF-IDF most similar *solved* examples (description + gold DOT) retrieved from the
   **same dataset's training pool** (self and identical descriptions excluded, Text2Arch pool also excludes every
   holdout paper). See `data/build_data.py` / `data/build_fewshot.py`.

Training recipe (main model, "M1"): Qwen3-8B, LoRA r16/α32/dropout .05 on all attention+MLP projections, AdamW lr 1e-4,
5-step warm-up then linear decay to 0.1, grad-accum 8, clip 1.0, bf16, max length 8192, loss on the target only,
non-thinking chat template, seed 20261207, 1 epoch over the mixed data, initialised from the Text2Arch gold-SFT adapter
("gfull", 1 epoch over 63,795 Text2Arch training rows). Mixed data = PAGED train (branching processes ×3, others ×1)
+ 6,000 random Text2Arch training rows = 10,205 rows. Decoding: greedy, max 2048 new tokens.

## Layout

| path | what |
|---|---|
| `data/build_data.py` | PAGED/Text2Arch mix, TF-IDF convention examples, PAGED test shots |
| `data/add_cards.py` | convention cards, branch oversampling, card-carrying eval inputs |
| `data/build_fewshot.py` | Text2Arch holdout500 retrieval inputs |
| `data/build_ablations.py` | single-factor ablation inputs (A3 no card, A7 random examples, A9 mix ratio, A8 K=1/5, A12 reworded card) |
| `data/make_dg_shots.py` | DiagramGen transfer inputs with Text2Arch card + examples |
| `runners/sft_runner.py` | LoRA SFT (`PM_MODEL`, `PM_SEED` env; any HF chat model) |
| `runners/gen_runner.py` | sharded greedy generation; `ADAPTER@α` = weight interpolation base + α(ft − base) |
| `runners/check_v2_equiv.py` | proves the multi-model runner gives the same token ids as the original Qwen3-8B runner (`sft_runner_v1.py`) and checks each base's chat template / end token / BOS |
| `eval/metric.py` | canonical strict Edge F1, PAGED branch-edge F1, paired bootstrap, permutation test |
| `eval/score_arms.py` | scores many arms on Text2Arch holdout500 + PAGED test with tests vs baselines |
| `tests/check_against_frozen.py` | item-by-item equality of `eval/metric.py` with the scorer that produced the reported numbers (0 differences on 300 items) |
| `slurm/make_jobs.py`, `slurm/submit.py` | job matrix for the ablation wave and the multi-base wave (Snellius) |

## Metric

Canonical strict Edge F1: the official Text2Arch `graph_metrics.py` functions (label similarity threshold .5), with both
graphs re-inserted in a canonical node order first (the official Hungarian matching otherwise depends on declaration
order), one uniform decode post-process for every arm (take the first complete graph, or close a cut-off one), and
unparsable outputs scored 0. PAGED branch-edge F1 restricts gold and predicted edges to those leaving a node with
out-degree > 1 or entering a node with in-degree > 1. The official scorer is not vendored (no licence file): set
`TEXT2ARCH_REPO` to a checkout of the official Text2Arch code.

## Results so far (Qwen3-8B, 2026-12-08)

| arm | Text2Arch holdout500 Edge F1 | PAGED test Edge F1 | PAGED branch-edge F1 |
|---|---|---|---|
| base (zero-shot) | .328 | .479 | .263 |
| Text2Arch gold SFT (gfull) | .383 | .443 | .220 |
| PAGED-only SFT (P) | .227 | .694 | .555 |
| mix + card (M0) | .374 | .699 | .572 |
| **CONDOR (M1, card + examples)** | **.391** | **.754** | **.645** |

M1 − P on PAGED: +.061 [.046, .076] (branch +.090 [.070, .112]); M1 − gfull on Text2Arch: +.007 (n.s.). Retrieval at
inference only (gfull + examples) gives PAGED .468: the gain needs training with the examples.

## Experiments running (2026-12-08)

* Ablations on Qwen3-8B: A1 plain mix, A3 examples without card, A5 PAGED-only with examples, A6 no examples at test,
  A7 random instead of TF-IDF examples, A8 K = 1 / 5, A9 mix ratio ×1 / ×2, A10 weight interpolation α = .5 / .7,
  A11 initialise from base instead of gfull, A12 reworded card.
* Bases trained with gold SFT then CONDOR: Qwen3-4B / 8B / 14B / 32B, Llama-3.1-8B-Instruct, Ministral-8B-Instruct.
* Zero-shot (+ inference-time retrieval) baselines: Qwen3-32B, Llama-3.3-70B-Instruct, GLM-4-32B-0414, Phi-4,
  DiagramAgent Code_Agent.

Data (Text2Arch, PAGED, DiagramGen) is not redistributed here; the builders read it from the paths at their top.
