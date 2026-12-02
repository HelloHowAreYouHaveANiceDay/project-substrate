# ec-model

The existing-conditions overlay: sheet layouts (ANSI B 11x17, Arch D), the title block and template scripts, the
`EC-Template-2026.rte`, `EC_*` shared parameters, the Revit scripts (sheet set, parameter check, tiled subdivisions,
prototype copy), the lidar footprint kit, QA checklists and templates. Requires `project-core@^1`.

## Unreleased

- `kit/shell_from_footprint.cs`: `dry:true` reads areas and counts before the rollback and guards the catch's rollback with `GetStatus()`, so a dry run reports instead of throwing. Rooms are made with `NewRoom(phase)` and placed from `get_PlanTopology(level, phase)`, so they are Existing without the read-only `ROOM_PHASE`; a room in the wrong phase fails that building.
- `kit/key_schedule_fill.cs`: positional method for new rows (insert, rename unmatched to `~tmp<i>`, assign CSV row i to element i), so filling 3 then 5 rows names C01-C05 and leaves none blank. Update-in-place by key is kept.
- `kit/qa_counts.cs` (new): toposolid, subdivision, room, roof and sheet counts as JSON; `expect` fails on any drop. `qa/MODEL.md` and `subdiv_tiled.cs`: never delete SketchPlanes in bulk.

## 1.1.1

- `kit/shell_from_footprint.cs`: a polygon footprint with no long edge now slopes every edge, and a flat roof stays at the eave instead of floating as a slab (#17).

## 1.1.0

- `.rte` 1.1.0, rebuilt by `revit/template.cs`: `EC_Zone` and `EC_Address` bindings; the types `EC-Ext 6in generic`, `EC-Roof gable`, `EC-Roof hip`, `EC-Floor slab 4in`; the families `EC-Door 3070` and `EC-Window 4030` (from the stock Door/Window family templates); `EC-BuildingTag` (multi-category tag, label `EC_BuildingId` + `EC_UnitCount`) and `EC Viewport Title` (label `View Name` + `View Scale`), both authored once through the Revit UI by pywinauto and committed under `revit/families/`; the ten `ECF-*` filters (building type A-D, support/context, confidence) with overrides in the `EC-Site 200`, `EC-Site Enlarged` and `EC-Confidence` view templates; object-style lineweights and the dash-dot `EC-PropertyLine`; seed schedules `EC Seed Schedule` and `EC Sheet List` with "Blank row before data" off (as are the two key schedules). `template.cs` reports an inventory (`wall_types`, `families`, `filters`, `seed_schedules`, `hand_steps`, ...) and loads the `EC-BuildingTag` / `EC Viewport Title` families from `args.families` when present.
- `revit/schedule_ui.py` + `revit/schedule_open.cs`: switch "Blank row before data" off on a schedule (no API for it).
- `kit/plan_section.cs`: a rotated building plan as a looking-down section with a verified orientation, neighbours hidden by `EC_BuildingId`, unit labels and a north arrow.
- `kit/shell_from_footprint.cs` (live smoke fix): opens its own outer Transaction. Without it exec ran no transaction for the script and the first SubTransaction threw. The hip roof type is duplicated inside the building's SubTransaction.
- `scripts/smoke-ec-model-kit.sh` (+ `scripts/smoke/`): the live smoke of the template inventory, shell_from_footprint, key_schedule_fill and plan_section on a scratch project.
- `kit/shell_from_footprint.cs` + `kit/prep_buildings.py`: a building shell from its footprint (level, floor, walls, gable/hip/flat roof, party walls, unit rooms), one rollback per building, for buildings that differ in size, pitch and azimuth. Rooms are set to phase Existing. `copy_proto.cs` now says it is only for identical units on a grid.
- `kit/key_schedule_fill.cs`: CSV rows to key elements of a key schedule (InsertRow + key name + fields), rerun-safe.
- `sheet/fill_sheet.cs`: deletes only the notes it wrote (tagged `ec-fill` in Comments), so other `ec-` notes such as view titles survive a rerun; `args.firm` replaces the title block's static FIRM NAME (edit family + reload); `scale: "auto"` is the viewports' common scale or "AS NOTED".
- `export/check_standard.py`: `:` in a sheet number or name is an error (Revit rejects it). MODEL-PLAN template notes it.
- `kit/smoke_view.cs`: a drafting view with one detail line, for exercising sheet scripts without model content.
- project-core skeleton `reference/standard.json`: example issuers (`county`, `housing-authority`, `local-news`).

## 1.0.0

- First release. Rules E1-E10, the standard and layout schemas, `export/check_standard.py`, `firm.json`.
- `revit/EC-Template-2026.rte`: built from a `<None>` project (no Autodesk template content). Phases Existing, Remodel,
  Proposed; the ec-Sheet-B title block and `ec-*` text types; the `EC_*` and `ECK_*` parameter bindings (OST_Subdivision
  included); 12 `EC-*` view templates; the `EC Conflicts` and `EC Sources` key schedules; "Schedule Default" at 3/32 in; one seed legend.
- `revit/template.cs`, `revit/phases_ui.py` (phases and legend dialogs), `sheet/build.sh`; `revit/sheetset.cs`, `revit/paramcheck.cs`.
- `kit/lidar/lidar_products.py`, `kit/subdiv_tiled.cs`, `kit/copy_proto.cs`, `kit/agenda/*`.
- Uses the shared `project-core@1.1.0` scripts `revit/probe.cs`, `check.cs`, `apply.cs`.
