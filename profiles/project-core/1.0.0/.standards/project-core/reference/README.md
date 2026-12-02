# reference tools

The machine-checkable half of the reference-folder standard. Python stdlib only, plus the `bim` CLI for the package.

| file | what |
|---|---|
| `reference-standard.json` | the default profile: areas, naming regex, issuer and doc-type codes, kinds, tiers, terms, status, derived-file rules, package settings |
| `manifest.schema.json` | one `reference/manifest.csv` row (JSON Schema; CSV column order in `x-column-order`) |
| `check_reference.py` | validates names, areas, hashes, manifest completeness, terms, scratch paths, and that no derived files sit under `reference/`. Exit 1 on any error |
| `build_package.py` | manifest -> reference package PDF (index, bookmarks, image appendices, attached manifest) via `bim pdf` |

```sh
uv run --no-project python .standards/project-core/reference/check_reference.py . --fill-hashes   # intake: hash new rows (never overwrites a hash)
uv run --no-project python .standards/project-core/reference/check_reference.py .                  # gate; --json for machine output
uv run --no-project python .standards/project-core/reference/build_package.py . [--internal]       # -> issued/<date>_self_reference-package_<slug>.pdf
```

A project overrides the default in `reference/standard.json` (objects merge, scalars and lists replace, a key ending `+` appends).
