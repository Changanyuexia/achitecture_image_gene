# Design Doc Diagram Generator

This project converts technical Markdown descriptions into editable diagram code and rendered images.

Core idea:

```text
technical MD -> structured JSON/typed graph IR -> validated diagram code -> SVG/PNG
```

The model does semantic extraction only. Local deterministic validators check structure, evidence, layout safety, and renderability before producing final diagrams.

## What Is Supported

- Architecture diagrams: overall, functional, technical, data, and tree composition diagrams.
- Basic flowcharts: currently demonstrated with `系统功能逻辑流程示意图`.

## Minimal Directory Layout

```text
dataset_build/
  architecture/
    data/                         # real test inputs and mock inputs, grouped by type
    templates/                    # real template samples only, grouped by type
    src/architecture_pipeline.py
    scripts/                       # run, render, validate helpers
    outputs/                       # generated demo outputs
  flowchart/
    data/                          # curated flowchart examples from docx
    src/typed_graph_validation.py
    scripts/                       # Qwen loop, validator, Graphviz renderer
    outputs/examples/              # generated demo output
```

## Setup

Create `.env.openrouter` locally:

```bash
OPENROUTER_API_KEY=your_key_here
OPENROUTER_MODEL=qwen/qwen3.6-27b
```

Install Graphviz for flowchart rendering:

```bash
brew install graphviz
```

## Run Architecture / Tree Diagrams

Single tree composition test:

```bash
python3 dataset_build/architecture/scripts/run_architecture_pipeline.py \
  dataset_build/architecture/data/树型组成结构图/树型组成结构图_test.md \
  --diagram-type 系统/模块/功能组成结构图 \
  --model qwen/qwen3.6-27b \
  --out-dir dataset_build/architecture/outputs/examples \
  --run-name 树型组成结构图_软件组成结构图
```

Architecture mock tests:

```bash
python3 dataset_build/architecture/scripts/run_all_architecture_md.py \
  --data-dir dataset_build/architecture/data \
  --out-dir dataset_build/architecture/outputs/architecture_tests \
  --model qwen/qwen3.6-27b \
  --clean
```

## Run Flowchart Demo

```bash
python3 dataset_build/flowchart/scripts/run_qwen_with_validator_loop.py \
  dataset_build/flowchart/data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md \
  --diagram-type 系统/功能逻辑流程图 \
  --model qwen/qwen3.6-27b \
  --out-dir dataset_build/flowchart/outputs/examples \
  --run-name 系统功能逻辑流程示意图
```

Output:

```text
dataset_build/flowchart/outputs/examples/系统功能逻辑流程示意图/final/
```

## Validation

Architecture:

```bash
python3 dataset_build/architecture/scripts/validate_render_quality.py \
  dataset_build/architecture/outputs/architecture_tests
```

Flowchart:

```bash
python3 dataset_build/flowchart/scripts/validate_typed_graph_no_gt.py \
  dataset_build/flowchart/outputs/examples/系统功能逻辑流程示意图/final/typed_graph_ir.json \
  --markdown-path dataset_build/flowchart/data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md
```

## No Data Leakage

- Qwen sees only the input MD, generic schema, and generic extraction rules.
- Reference XML/PNG is used only to abstract renderer style and layout constraints.
- Ground truth or reference diagram text is not inserted into prompts.
- Validators report structural issues; they do not provide target answers.
