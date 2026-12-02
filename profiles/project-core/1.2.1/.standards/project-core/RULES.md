# project-core rules

Agents and humans follow these in every project that vendors `project-core`. `node .standards/check.mjs` enforces PC1-PC5.

- **PC1 tree.** The project root holds `reference/`, `work/`, `model/` and `issued/`. `reference/` has the six areas `docs`, `measured`, `imagery`, `records`, `field`, `web`, plus `manifest.csv`, `standard.json` and `README.md` at its root and nothing else.
- **PC2 naming.** Reference files are named `<yyyy-mm-dd>_<issuer>_<doc-type>_<short>.<ext>`. The date is the document's own date (`00` for an unknown month or day), never the download date. Issuer and doc-type codes come from the merged standard.
- **PC3 manifest.** Every file under `reference/` has one row in `reference/manifest.csv` (columns and enums per `reference/manifest.schema.json`). Terms are set for every row; internal-only imagery never goes on an issued sheet.
- **PC4 immutability.** A reference original is never edited, renamed or re-encoded. The sha256 in the manifest is fixed at intake. Derived files (extracts, crops, previews, scripts) live in `work/` or `model/`, never in `reference/`.
- **PC5 big binaries.** Large measured data and issued PDFs go through git-lfs (`.gitattributes` in the skeleton). The current model `.rvt` is ignored by default: record its sha256 in `model/MODEL.sha256` and keep a backup pointer outside the repo.
- **PC6 project.json.** `project.json` names the project and gives `model` as a path relative to the project directory. It carries no host paths.

Run by hand: `uv run --no-project python .standards/project-core/reference/check_reference.py . [--fill-hashes]` and `uv run --no-project python .standards/project-core/check_project.py .`.
