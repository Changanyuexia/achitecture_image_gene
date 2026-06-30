# UML Use Case Renderer

这个目录用于渲染军用文档中的 UML 用例图。

## 支持图类型

- 带系统边界的角色与功能用例图
- 单 actor / 多 actor 到系统功能用例的关联图
- 用例之间的 include / extend / generalization 关系

## 技术路线

```text
Markdown / DOCX
  -> Qwen / manual extraction
  -> use_case_ir
  -> validator
  -> SVG renderer
  -> PNG
```

用例图不适合直接放到普通流程图里，也不适合用架构流程图模板。它的核心视觉元素是：

- actor stick figure
- system boundary
- use case ellipse
- actor-usecase association
- usecase-usecase dependency, such as include / extend

## 常用命令

Qwen 从 MD 抽取用例图 IR，并渲染：

```bash
python3 dataset_build/usecase/scripts/run_qwen_usecase.py \
  dataset_build/usecase/data/UML用例图/角色与功能用例示意图1/角色与功能用例示意图1.md \
  --out-dir dataset_build/usecase/outputs/qwen \
  --run-name 角色与功能用例示意图1_qwen
```

`run_qwen_usecase.py` 默认会剥掉 MD 中的 `## 抽取结果` 段，避免把人工答案直接喂给模型；如果确实要保留该段，可加 `--keep-extraction-summary`。

手工/标准 IR 直接渲染：

```bash
python3 dataset_build/usecase/scripts/render_usecase.py \
  dataset_build/usecase/data/UML用例图/角色与功能用例示意图1/usecase_ir.json \
  --out-dir dataset_build/usecase/outputs/safety_check \
  --run-name 角色与功能用例示意图1
```

```bash
python3 dataset_build/usecase/scripts/render_usecase.py \
  dataset_build/usecase/data/UML用例图/角色与功能用例示意图2/usecase_ir.json \
  --out-dir dataset_build/usecase/outputs/safety_check \
  --run-name 角色与功能用例示意图2
```
