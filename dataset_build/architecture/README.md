# Architecture Diagram Pipeline

Architecture diagrams follow:

```text
MD -> architecture.json -> deterministic validation -> draw.io XML -> PNG
```

Qwen extracts hierarchy and labels. Local code repairs source-grounded omissions, validates structure/content/layout, then renders XML.

## Supported Types

- `总体架构图`
- `功能架构图`
- `技术架构图`
- `数据架构图`
- `系统/模块/功能组成结构图` / `树型组成结构图`

## Directory Layout

```text
architecture/
  data/
    {diagram_type}/
      *_test.md
      *_test_source.png|emf
      *_mock*.md
  templates/
    {diagram_type}/
      *_template.md
      *_template.png
      *_template.xml
      *_template.json        # when available
  src/architecture_pipeline.py
  scripts/
  outputs/
    examples/
    architecture_tests/
```

`data/` is for real test inputs and mock inputs. `templates/` is only for real template samples.

## Run Tree Composition Demo

```bash
python3 dataset_build/architecture/scripts/run_architecture_pipeline.py \
  dataset_build/architecture/data/树型组成结构图/树型组成结构图_test.md \
  --diagram-type 系统/模块/功能组成结构图 \
  --model qwen/qwen3.6-27b \
  --out-dir dataset_build/architecture/outputs/examples \
  --run-name 树型组成结构图_软件组成结构图
```

## Run Architecture Tests

This runs real `*_test.md` files and `*_mock*.md` files under the same `data/` tree:

```bash
python3 dataset_build/architecture/scripts/run_all_architecture_md.py \
  --data-dir dataset_build/architecture/data \
  --out-dir dataset_build/architecture/outputs/architecture_tests \
  --model qwen/qwen3.6-27b \
  --clean
```

Current checked result for the 12 mock cases:

- 12/12 structure validations passed.
- Render quality failed count is 0.
- Two extreme stress samples are intentionally long diagrams and only have aspect-ratio warnings.

## Template Use

Each type keeps its template files in `templates/{diagram_type}/`.

The template XML/PNG is used only to abstract style and layout behavior. It is not inserted into Qwen prompts and is not used as a target answer.

