# <NAME>

- `reference/`: originals only, kept as received. They are immutable, and every file has a row in `reference/manifest.csv`.
- `work/`: derived material. `notes/` holds findings and synthesis; `analysis/`, `extract/` (OCR and text) and `scripts/` hold the rest.
- `model/`: the model build (Revit, families, prep, renders, exports).
- `issued/`: what left the office, one dated file or folder per issue.

Check: `node .standards/check.mjs` (locks, then `check_project.py` and `check_reference.py`).
Rules: `.standards/project-core/RULES.md`. Agent rules: `AGENTS.md`.
