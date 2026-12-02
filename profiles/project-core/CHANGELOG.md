# project-core

The generic layer of an agentic, bim-cli powered project: skeleton, reference-folder tools, export checks, QA
checklist, templates, agent fragments and the pinned exec runner.

## 1.2.2

- `reference/check_reference.py`: `--fix-cells` rewrites a row's `date`/`issuer`/`doc_type` cells from its file name (dry run;
  `--write` applies). `--suggest-issuers` lists issuer ids in names that the standard does not know, as a paste-ready
  `"issuers"` block for `reference/standard.json`. An unknown doc type error now lists the allowed ones.
- PEP 723 inline metadata (`# /// script`: `requires-python`, `dependencies`) on every kit script that imports a third-party
  module (`check_export.py`, `contact.py`, `render_pdf.py`, `prep_polygons.py`, ec-model `prep_buildings.py`), so
  `uv run <script>` needs no `--with` flags.
- `revit/check.cs` returns the report object itself instead of a JSON string, so `bim revit exec` output shows the report (E1, SB-E7).
- `revit/check.cs` (and the shared CHECK region in `apply.cs`): `static-text-drift` compares every text in the title block family with the layout's labels and static words, so a family built from an older layout (an old baked note) is reported. It runs only under `--no-transaction` (EditFamily needs no open transaction); inside apply's transaction it is skipped (SB-E2).

## 1.2.1

- `kit/run.py`: `--allow-no-doc` passthrough (scripts that run with no active document, such as `sheet/new_project.cs`). A relative
  `--log` now resolves against the project root (nearest parent of the cwd with `project.json`; the cwd if none) instead of the cwd,
  and the log path is printed to stderr after every run.
- `reference/build_package.py`: each PDF is probed with `bim pdf info` first. An unreadable one is listed as "not paginated:
  unreadable PDF (<error>)", left out of the merge and counted as `skipped` in the summary; `--strict` keeps the old abort.
- `reference/reference-standard.json`: new `plan` doc type (adopted or draft plan: general plan, housing element, specific plan).

## 1.2.0

- `kit/run.py`: `--no-transaction` (passthrough to exec for saves, family loads and `OpenAndActivateDocument`; refused with
  `--rollback-first` or `--elements` above 20) and `--quiet` (prints only ok/counts/errors; the full reply goes to `--log`).
- `kit/prep_polygons.py`: simplify (default 1 ft) and split polygons to at most N vertices (default 150) with shapely, so
  `subdiv_tiled.cs` never skips one.

## 1.1.0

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
