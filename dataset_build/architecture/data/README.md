# Architecture Test Data

`data/` contains inputs used for generation and evaluation.

Each diagram type has one directory:

```text
{diagram_type}/
  {diagram_type}_test.md
  {diagram_type}_test_source.png|emf
  {diagram_type}_mock01_*.md
  {diagram_type}_mock02_*.md
```

Real test data and mock data are intentionally kept at the same level. Mock files are identified by the `_mock` suffix in the filename.

Template files do not live here. They are under `architecture/templates/{diagram_type}/`.

