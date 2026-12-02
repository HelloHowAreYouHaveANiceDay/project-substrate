# ec-model rules

An ec-model project is an existing-conditions Revit model built from public records, lidar, drawings and site visits, issued as a short sheet set. It follows `project-core` (PC1-PC6) and adds E1-E10. `node .standards/check.mjs` enforces E1-E5 offline; the rest are reviewed with `qa/MODEL.md` and the sheet checklist.

- **E1 profile pin.** `model/standards/standard.json` carries `"profile": "ec-model@<x.y.z>"` and the vendored lock says the same version. A mismatch is an error: upgrade with `sync.mjs bump ec-model`, never by editing the pin.
- **E2 standard chain.** `standard.json` extends `.standards/ec-model/firm.json` (and a client file, if any). Precedence is firm < client < project. A project file holds overrides only; objects merge key by key, scalars and lists replace, a key ending `+` appends.
- **E3 the title block is the layout.** The sheet frame, strip and static words come from one layout file (`sheet/layout-ansi-b.json`, `layout-arch-d.json`, or a project copy). No stock frame, no second frame, no application logo. `standard.json` `layout` names it, and `sheet.size_in` must equal the layout's size. ANSI B (11x17) is the default.
- **E4 sheet set.** `sheet.set` lists sheets in issue order, grouped by `sheet.set_order` (cover, then G, C, A). A listed sheet that does not exist yet is marked `planned`: a warning while drafting, an error under `--final`.
- **E5 no raster.** Zero raster images per page unless the sheet is listed in `export.raster_waivers`. Media box matches the layout within `export.media_box_tol_pt`.
- **E6 every element has a source and a confidence.** `EC_Source` names the manifest id and page; `EC_Confidence` is one of measured, drawn, inferred, assumed. Disagreeing sources become a conflict row (`EC_ConflictIds`), never a silent choice.
- **E7 parameters.** The `EC_*` shared parameters are bound as `params/bindings.json` says, including `OST_Subdivision`. Categories listed under `known_refusals` are skipped on purpose.
- **E8 not a survey.** Every sheet carries the existing-conditions disclaimer from the layout. `export.conformance` is `drawing` unless a licensed surveyor signs the data.
- **E9 one CRS.** Record the horizontal EPSG code and vertical datum in `crs` and the BRIEF before modeling. Never mix feet and meters.
- **E10 internal-only imagery** never appears on an issued sheet (PC3).

Requires `project-core@^1` (`check.json` `requires`). Run by hand: `uv run --no-project python .standards/ec-model/export/check_standard.py model/standards/standard.json [--final]`.

## Template (`revit/EC-Template-2026.rte`)

- **Base: `<None>`.** The template is built from a Revit project created without a template file (`app.NewProjectDocument(UnitSystem.Imperial)`), stripped, purged and saved as `.rte`. No Autodesk template content (families, view templates, styles) is in it; only Revit's built-in defaults (SUBSTRATE P2). **Exception since 1.1.0:** `EC-Door 3070` and `EC-Window 4030` are generated from the stock `Door.rft` / `Window.rft` family templates of the building machine (no door/window library ships with Revit), so they carry that template's empty geometry; this needs the owner's OK under SUBSTRATE P2 before the `.rte` is redistributed. It has the Existing and New Construction phases renamed to Existing, Remodel, Proposed, the title block family and `ec-*` text types from the layout, the `EC_*` and `ECK_*` bindings, 12 `EC-*` view templates, the `EC Conflicts` and `EC Sources` key schedules, "Schedule Default" at 3/32 in, and one seed legend (`EC Legend`).
- **Build:** `sheet/build.sh` (title block, base, `revit/template.cs`), then the UI steps the API cannot do (`revit/phases_ui.py`: phases, seed legend; `revit/schedule_ui.py`: "Blank row before data" off on every seed schedule, one per active schedule view, `revit/schedule_open.cs` makes it active; the EC-BuildingTag and EC Viewport Title label families are authored in the family editor and passed as `args.families`), then save as `.rte`, then `node scripts/scrub-rte.mjs` (Revit writes the save path and a temp path into the file; the privacy gate fails on them). Scripts that need a schedule duplicate the seed (`EC Seed Schedule`, `EC Sheet List`, `EC Conflicts`, `EC Sources`): a duplicate keeps the appearance, `CreateSchedule` does not.
- **Rotated buildings:** no API rotates a plan view's crop. `kit/plan_section.cs` makes a looking-down section along the building's axis (verified orientation), hides neighbours by `EC_BuildingId` and labels the units. Record the plan as a section-based plan in the conflicts list.
- **Use:** `new_project.cs` creates the project from the `.rte` (`app.NewProjectDocument(<rte>)`).

