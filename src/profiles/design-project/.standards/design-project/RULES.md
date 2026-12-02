# design-project rules

A design-project is a single-building design or design-development (DD) Revit project: a drawn set issued on large sheets, with a project-owned title block and an optional stamp panel. It follows `project-core` (PC1-PC6) and adds D1-D7. `node .standards/check.mjs` enforces D1-D3 offline; the rest are reviewed with `qa/DESIGN.md` and the sheet checklist.

- **D1 profile pin.** `model/standards/standard.json` carries `"profile": "design-project@<x.y.z>"` and the vendored lock says the same version. Upgrade with `sync.mjs bump design-project`, never by editing the pin.
- **D2 standard chain.** `standard.json` extends `.standards/design-project/firm.json` (and a client file, if any). Precedence is firm < client < project; a project file holds overrides only. Objects merge key by key, scalars and lists replace, a key ending `+` appends.
- **D3 sheet set and waivers.** `sheet.set` lists sheets in issue order with no duplicates. Every `gate.waivers` entry names a sheet of the set and a reason, and is deleted when the cause is fixed.
- **D4 stamp is optional.** `stamp_layout` and `stamp_config` appear together or not at all. v0.1 ships **no stamp scripts**: a project that stamps keeps its own until the stamp design is decided. The schema keeps both keys so such a project still validates.
- **D5 one frame.** Each sheet has exactly one title block of `frame.family` (or a family named in `frame.replaces`, to be swapped). No second frame, no stock logo.
- **D6 the gate is data.** The Revit check/apply scripts in `project-core/revit/` read `standard.json`; fix the standard, not the script. Run check before apply, and apply with a dry run first.
- **D7 no raster** unless the sheet is in `export.raster_waivers`. The media box matches `export.media_box_pt` within `export.media_box_tol_pt`.

v0.1 is thin on purpose: a schema, templates, a checklist and agent rules. The core Revit scripts resolve the frame from a layout json, so a design project that wants `check`/`apply` provides a project layout file and names it in `layout`.

Requires `project-core@^1`. Run by hand: `uv run --no-project python .standards/design-project/export/check_design.py model/standards/standard.json`.
