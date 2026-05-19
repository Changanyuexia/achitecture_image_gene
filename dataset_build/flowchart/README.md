# Flowchart Pipeline

The flowchart pipeline follows:

```text
MD -> typed_graph_ir.json -> deterministic validator -> Graphviz DOT -> SVG/PNG
```

Qwen extracts nodes and edges. The local validator checks schema, edge endpoints, isolated nodes, start/end reachability, branch/merge structure, and evidence grounding. If validation fails, Qwen receives only the validator checklist and repairs the JSON.

## Demo Input

```text
data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md
```

## Run

```bash
python3 dataset_build/flowchart/scripts/run_qwen_with_validator_loop.py \
  dataset_build/flowchart/data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md \
  --diagram-type 系统/功能逻辑流程图 \
  --model qwen/qwen3.6-27b \
  --out-dir dataset_build/flowchart/outputs/examples \
  --run-name 系统功能逻辑流程示意图
```

## Output

```text
outputs/examples/系统功能逻辑流程示意图/
  input.md
  summary.json
  final/
    typed_graph_ir.json
    validation.json
    diagram.dot
    diagram.svg
    diagram.png
```

Current demo result: 2 Qwen rounds, validator passed, 0 errors, 0 warnings.

