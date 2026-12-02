# project-substrate

Agentic project substrate for [bim-cli](https://github.com/HelloHowAreYouHaveANiceDay/bim-cli): a
standards-format kit that gives every agent-run, bim-cli powered project the same skeleton, checks and
agent rules. Public, Apache-2.0.

**Status:** `project-core@1.1.0`, `ec-model@1.0.0` (with `revit/EC-Template-2026.rte`, built from a `<None>` project, no
Autodesk template content) and `design-project@0.1.0` are released. `scripts/smoke-ec-model.sh` runs the end-to-end smoke
(`substrate.mjs new`, sheets, export, checks) on a real Revit. `scripts/release.mjs` is the standards release script plus
binary-file support (the `.rte`); `scripts/scrub-rte.mjs` removes host paths Revit writes into a saved `.rte`.

## What is here

| Path | What |
|---|---|
| `src/profiles/<name>/` | working copy of each profile (released snapshots are cut from it) |
| `profiles/<name>/<x.y.z>/` | released, append-only, with `SHA256SUMS`; `profiles/<name>/VERSIONS` lists them |
| `substrate.mjs` | `new`, `adopt --dry-run`, `describe`. Zero dependencies |
| `scripts/privacy.mjs` | the public-repo privacy gate (below) |
| `tests/` | `node:test` (`npm test`) and pytest (`npm run test:py`); fixtures are synthetic only |

Profiles:

- `base`: byte copy of the standards repo's `base` (the gate `.standards/check.mjs`, `.editorconfig`,
  `.gitattributes`). `sync.mjs` requires it, and a test asserts it equals the pinned standards release.
- `project-core`: skeleton, reference-folder tools, export checks (`check_export.py`), kit scripts
  (`run.py`, `contact.py`, `render_pdf.py`), templates, QA checklist, schemas, agent fragments.

- `ec-model` (overlay, released): sheet layouts (`layout-ansi-b.json` 11x17 default, `layout-arch-d.json`)
  and the title-block scripts (`titleblock.cs`, `project_template.cs`, `new_project.cs`, `fill_sheet.cs`, `build.sh`),
  `firm.json` (placeholder firm fields), `schema/` (standard and layout), `export/check_standard.py`, `params/` (the
  `EC_*` shared parameters and category bindings), templates (MODEL-PLAN, SITE-VISIT, PRA), `qa/MODEL.md`, reference
  agenda crawlers (`kit/agenda/`), rules E1-E10, and the skeleton (`BRIEF.md`, `NEXT.md`,
  `model/standards/standard.json`). `node substrate.mjs new <dir> --type ec-model --name <NAME> [--size ansi-b|arch-d]`
  gives a project that passes `node .standards/check.mjs` (which runs `check_standard.py`).

The skeleton ships inside the profile (`.standards/project-core/skeleton/`, so it is version-matched) and
`substrate.mjs new` copies it into the project; files named `dot_x` become `.x`.

## Start a project

1. Install bim-cli and the tools: Node 20+, `uv`, `git`.
2. `git clone https://github.com/HelloHowAreYouHaveANiceDay/project-substrate && cd project-substrate && npm ci`
3. `node substrate.mjs new ../my-project --type core --name my-project`
4. `cd ../my-project && node .standards/check.mjs`, then `bim project status`.

`new` refuses a non-empty directory. It vendors the profiles with the standards repo's `sync.mjs` (pinned in
`package.json`), copies the skeleton, writes `project.json` (`model` is relative to the project dir), runs
`git init` and commits. Upgrade later with `node <standards>/sync.mjs bump project-core`.
`node substrate.mjs adopt <dir> --type core --dry-run` lists what adopting an existing folder would move, add
and conflict with; it never writes.

## Privacy gate

No project data lives in this repo: no project names, addresses, parcel numbers, people, host paths, internal
IPs or tokens. `node scripts/privacy.mjs` fails on any hit in tracked files (binaries through string
extraction):

1. **Public patterns:** host paths (Windows drive, UNC, `/Users/<name>`), private IPv4 ranges, token shapes
   (GitHub, `sk-`, Slack, AWS, JWT), emails outside `@example.com|org`, parcel-number shapes, US street
   addresses, Slack ids.
2. **Private denylist** (names of projects, people, orgs, hosts). A public list would leak what it guards, so it
   is never committed: pass `--denylist <file>` or set `SUBSTRATE_DENYLIST` (newline-separated,
   case-insensitive). Hits name the entry number, never the word. Without a list the gate prints
   `denylist: skipped`; `--require-denylist` (CI on main) fails instead.
3. **Allowlist:** `privacy-allow.txt`, one `<path-glob>:<pattern-id>:<reason>` per line. A line without a
   reason is an error, and reviewers see every change in the diff.

Options: `--root <dir>`, `--no-git` (walk the directory), `--json`.

## License

Apache-2.0, see `LICENSE`.
