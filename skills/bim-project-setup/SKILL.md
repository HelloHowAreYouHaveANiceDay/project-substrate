---
name: bim-project-setup
description: "Use when starting a bim-cli project from the substrate."
---

# Set up a bim-cli project from project-substrate

**TL;DR:** Instantiate with `node substrate.mjs new`, fill `BRIEF.md`, run the gate, commit. The BRIEF wins over every other file. Nothing project-specific ever goes back into the substrate.

## When to use
A new building, site or design job that will be modeled with `bim` verbs and worked on by agents, and that needs a folder an outside reviewer can pick up cold.

## Steps
1. **Pick the profile.** `ec-model` for an existing-conditions model built from public records plus lidar. `design-project` for a design job with option studies and markup rounds. Both extend `project-core`.
2. **Instantiate** in a directory outside the substrate clone:
   `node substrate.mjs new <dir> --type ec-model --name "<project name>"`
   Add `--dry-run --json` first to see the file list. The command writes the skeleton, vendors the profile into `.standards/`, pins the kit version in `.standards.json`, and initialises git with LFS rules for `reference/measured/**` and `issued/**`.
3. **Write `BRIEF.md`.** It holds the property facts, the coordinate system (one EPSG for everything), the sheet size, the output layout, the conflicts known so far, and access notes. It outranks slice cards, plans and notes. When something disagrees with it, follow it and log the conflict.
4. **Fill `project.json`** (validated by `.standards/project-core/schema/project.schema.json`): name, type, units, EPSG, sheet set, model path relative to the project root. Use relative paths so the folder can move.
5. **Run the gate:** `node .standards/check.mjs`. It runs `check_project.py` and `check_reference.py`. Fix before the first commit.
6. **Commit** with a message that says what and why. Add a private README pointer for the backup location of the model; the model file itself is ignored by default and tracked by a sha256 in `model/MODEL.sha256`.

## Folder contract
- `reference/` originals only (see `reference-intake`). `work/` derived. `model/` the build. `issued/` what left the office.
- `AGENTS.md` lists the rule fragments the agent must follow (`agents/` in the substrate): project rules, Revit safety, and the overlay rules.
- Logs: `model/LOG.md` one entry per run; `model/DOGFOOD.md` friction with the tooling; `model/REVIEW.md` QA results.

## Rules
- Project data (names, addresses, parcel numbers, people, host paths) lives in the project repo only. A public substrate or standards repo never receives it.
- Start from a pinned substrate version. Upgrade with the standards `sync` command, never by hand-editing `.standards/`.
- Friction you hit goes in `DOGFOOD.md`, then becomes an issue against the substrate, not a local patch to vendored files.

## Pitfalls
- One kit per `.standards.json`: a project cannot mix the stock base profile and the substrate kit by hand.
- Editing vendored files under `.standards/` fails the gate's checksum check. Change the substrate and re-sync.
