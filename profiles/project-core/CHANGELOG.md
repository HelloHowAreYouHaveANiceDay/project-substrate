# project-core

The generic layer of an agentic, bim-cli powered project: skeleton, reference-folder tools, export checks, QA
checklist, templates, agent fragments and the pinned exec runner.

## Unreleased (1.1.0 at X5)

- `revit/probe.cs`, `revit/check.cs`, `revit/apply.cs`: the title-block gate, generalised. The frame and the reserved strip come
  from the layout json (no stock geometry); `title_block.replaces` is a list; `origin_offsets_ft` is per layout; a `sheet.set`
  sheet not yet in the model is `planned` (a warning, an error with `"final":true`); text notes of the layout's `text_prefix`
  are allowed in the strip. `check.cs` and `apply.cs` share byte-identical REV and CHECK regions.
- `kit/run.py`: `--dry-run` (alias of `--print`), `--elements N` (rollback-first above 20).

## 1.0.0

- First release. Skeleton (project-owned, copied by `substrate.mjs new`): `reference/` areas, `work/`, `model/`,
  `issued/`, README, BRIEF, AGENTS, CLAUDE, `.gitignore`, LFS `.gitattributes` for measured data and issued PDFs.
- Locked tools: `check_project.py` (project.json and tree), `reference/` (`check_reference.py`,
  `build_package.py`, `reference-standard.json`, `manifest.schema.json`), `export/check_export.py` (media box,
  raster count, determinism, titleblock baseline, set order, page labels, stock text), `kit/run.py`,
  `kit/contact.py`, `kit/render_pdf.py`.
- Templates: BRIEF, BUILD-BRIEF, SLICE-CARD, LOG, DOGFOOD, REVIEW. QA: sheet checklist. Schemas: project and base
  standard. Agent fragments: `AGENTS.project.md`, `AGENTS.revit-safety.md`. Rules PC1-PC6.
