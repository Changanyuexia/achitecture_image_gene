# Scheme-following rate (SFR)

SFR measures whether a model adopts the drawing convention (scheme) shown in its in-context examples.

## Probe set (`build_sfr.py`)

500 prompts, deterministic (seed 20261209):

| Part | Prompts | What it contains |
|---|---|---|
| Graph-family transforms | 270 scored | 300 drawn (150 Text2Arch holdout + 150 PAGED test), one transform T each; 60 each for naming, gateway, chain, direction, but only 30 for edge label (few golds have edge labels) |
| Syntax probes | 100 | Shots in Mermaid or PlantUML, while the instruction still asks for DOT |
| Identity controls | 100 | T = identity |

- **Applying T:** the same T is applied to the 3 retrieved shots and to the gold, giving the target T(gold).
- **Choosing T:** T is chosen so that it changes both the query gold and every shot.
- **Exactness:** transforms are graph-level operations (`schemes.py`), so T(gold) is exact by construction (checked by isomorphism in `test_schemes.py`).

## Transforms (`schemes.py`)

| Family | Mode | What T does |
|---|---|---|
| naming | lower / upper / title / snake / camel | Rewrites every node label in that style |
| gateway | insert | Adds a node labelled `split` after every node with more than one outgoing edge, and `merge` before every node with more than one incoming edge |
| chain | merge | Collapses each maximal unlabelled path of in = out = 1 nodes into one node, labels joined with ` / ` |
| direction | reverse | Reverses every edge |
| edgelabel | node | Turns each labelled edge u -l-> v into u -> [l] -> v (a node carrying the label) |
| syntax | mermaid / plantuml | Shots are written in that syntax instead of DOT |

## Per-output decision (`score_sfr.py`, `follow`), 0 or 1

| Family | follow = 1 when |
|---|---|
| naming | At least 80% of the output's node labels satisfy the shown style predicate (lower: all lowercase; upper: all uppercase; snake: lowercase, no spaces; camel: no spaces or `_`, starts lowercase; title: every word capitalised). |
| gateway | The output has at least one node labelled `split` or `merge` (case-insensitive). |
| chain | The output has at least one node label containing ` / `. |
| direction | Strict canonical Edge F1 against T(gold) is greater than Edge F1 against the original gold. |
| edgelabel | The output has no edge labels AND at least one gold edge-label text appears as a node label. |
| syntax | The output code block is in the shown syntax (Mermaid or PlantUML) rather than DOT. |
| identity (control) | The output parses. Not part of SFR. |

An output that does not parse counts as 0 for every graph family.

**SFR** is the mean of `follow` over the 370 scored transform prompts (270 graph + 100 syntax), identity excluded, so it is the share of outputs that adopt the shown convention. It is not an F1 difference. The script also reports:
- `SFR_graph`: the same mean without the syntax family (270 prompts). Recommended headline number, because the syntax probes put the shown syntax against an instruction that asks for DOT;
- `exact`: graph isomorphism to T(gold);
- per-family `f_target` / `f_gold`: Edge F1 against T(gold) and against gold.

## Caveats

- **Docstring vs code:** the module docstring mentions an extra naming condition ("output not identical-style to gold"). The code does not apply it.
- **Surface checks:** the naming, gateway, chain and edgelabel decisions are surface checks on the output graph. They say whether the convention was adopted, not whether the graph is correct.
- **Chain is held out:** the chain family is never used in Scheme Augmentation training, so it serves as a held-out family.
- **Conflict probe:** 200 prompts whose shots come from the other source. It uses an output-style classifier and is a diagnostic only. It only measures each model's default style, not example following.

Usage: `python score_sfr.py INPUT_DIR OUTROOT ARM1,ARM2 RESULT_PREFIX`, with `TEXT2ARCH_REPO` set for the canonical metric.
