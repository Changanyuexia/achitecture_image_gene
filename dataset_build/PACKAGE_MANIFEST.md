# Diagram Generation Handoff Package

## Included

- `README.md`: overall capability and workflow description.
- `DIAGRAM_WORK_HANDOFF.md`: project handoff notes.
- `LOW_DATA_DIAGRAM_BENCHMARK.md`: benchmark/evaluation notes for low-data diagram generation.
- `architecture/`: architecture diagram renderers, source data, domain templates, and draw.io/SVG pipeline code.
- `architecture flowchart/`: DFD, cross-functional swimlane, compound/module group, physical deployment, and topology renderers, source IR/MD, spatial primitive docs, validators, and stress scripts.
- `flowchart/`: typed graph IR, Graphviz renderer, validators, source data, and flowchart README.
- `uml sequence/`: UML sequence renderer and data.
- `time/`: Gantt/time renderer and data.
- `usecase/`: UML use case renderer and data.
- `showcase_standard_diagrams/`: curated PNG/SVG examples for all currently supported diagram families.

## Excluded

- Historical `outputs/` directories except curated examples already copied into `showcase_standard_diagrams/`.
- `__pycache__`, `.DS_Store`, local caches, generated package files, extracted zip scratch directories, and old archives.
- Local environment files and API keys.
- Large or duplicate live-run artifacts such as `qwen_live_showcase/`.

## Current Standard Showcase Families

- Architecture diagrams: overall, functional, technical, data, tree/component structure.
- Architecture-flowchart diagrams: DFD, cross-functional swimlane, compound/module grouping, physical deployment.
- Interface topology: internal and external communication topology.
- Flowchart family: system logic, algorithm flow, state transition, page interaction.
- UML sequence.
- UML use case.
- Gantt/time chart.
