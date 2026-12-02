# ec-model

The existing-conditions overlay: sheet layouts (ANSI B 11x17, Arch D), the title block and template scripts, the
`EC-Template-2026.rte`, `EC_*` shared parameters, the Revit scripts (sheet set, parameter check, tiled subdivisions,
prototype copy), the lidar footprint kit, QA checklists and templates. Requires `project-core@^1`.

## 1.1.3

- `.rte` rebuilt from the 1.1.2 layout (SB-E2, SB-E3, SB-E5): the title block family no longer bakes the old "lidar and drawings" note (the disclaimer is a layout field), `revit/template.cs` adds the `EC-NoTitle` viewport type (title and extension line off), sets the EC-Door 3070 / EC-Window 4030 subcategory line colours (Glass, Frame/Mullion, Opening, Sill/Head, ...) to black, and the EC_Permit* parameters are bound. The reply of `template.cs` gains `viewport_types` and `subcat_colors`. `sheet/project_template.cs` keeps the stock viewport types through its purge (an unused `Section 1` was deleted otherwise).
- `kit/openings_from_module.cs`: nested args (`module`, `families`, `sill_ft`) are read as objects. exec hands them over as objects, so the first live run failed with "args.module is required" (found by the E2 smoke).
- `scripts/smoke-ec-model-kit.sh` (live Revit): an openings pair (`W W D W | W D W W` on a 2-unit rect at 45 degrees: dry first, 8 openings, doors symmetric about the party wall, rerun skipped), the title block static text (no "drawings"/"lidar" note, `check.cs` reports no `static-text-drift`) and an inventory diff against `tests/fixtures/rte-1.1.3-inventory.json` (`--write-fixture` rewrites it).
- `kit/preflight.py` and a `preflight` block in `firm.json` / `standard.schema.json` (min bim and driver versions, required verb args, kit files, forbidden strings). It prints `{ok, missing}` and exits non-zero on a miss, so a plan says "run preflight.py, ok:true" instead of a prose flag check (TP-E1).
- `templates/MODEL-PLAN.md`: an `Openings` section with `front:` / `rear:` sequence strings (`|` = party wall) as data, head = sill + family height, a "compare with source elevation" step for M6 and M9, and a preflight-only precondition (TP-E1, TP-E2).
- `kit/openings_from_module.cs`: places doors and windows on a building's front and rear walls from the sequence strings, split at party walls, with source/confidence/conflict tags, `dry:true`, and per-type counts and `noHost` in the result (SB-E1).
- `params/bindings.json` + `EC_SharedParams.txt`: `EC_PermitNo`, `EC_PermitRecord`, `EC_PlanType`, `EC_PermitConf`, `EC_TypeConf` (text, same categories as `EC_BuildingId`) (SB-E4).
- `kit/lidar/lidar_products.py`: `buildings.csv` gains `rect_fill` (outline area / minimum rotated rectangle; under about 0.8 = L, Z or T plan) and `ridge_offset_ft` (signed ridge offset from the long-axis centre line; positive = left of the axis at its azimuth in [0,180)). New `overview.png`: roof-height map with the parcel, footprints labelled by `buildings.csv` id, and tree tops (SB-E6).

## 1.1.2

- `sheet/fill_sheet.cs`: owns its notes by TYPE (`ec-fill-<style>`), not by Comments (a TextNote has no Comments parameter in Revit 2026, so every sheet threw). Other `ec-` notes such as view titles survive a rerun. New `sheet/set_firm.cs` (run with `--no-transaction`); `fill_sheet.cs` refuses `args.firm`. The layout's `disclaimer` is a field, filled from `sheet.disclaimer_sources`, and `check_standard.py` warns when it is missing.
- `kit/prep_buildings.py`: `--shape auto` is the default (polygon when rect/outline area > 1.15; `shape_reason` on every row). A polygon with 2 units gets a party wall (on the reflex pair for a Z, an equal-area cut for an L) and one room point per unit. `kit/lidar/lidar_products.py` adds `parcel_id` to buildings.csv and trees.csv for FeatureCollection parcels.
- `scripts/smoke-ec-model-kit.sh` (live Revit): fill_sheet twice with a foreign note, `dry:true` shells, room phase Existing, a Z outline through `--shape auto`, key fill 3 then 5 rows, qa_counts.
- `kit/shell_from_footprint.cs`: `dry:true` reads areas and counts before the rollback and guards the catch's rollback with `GetStatus()`, so a dry run reports instead of throwing. Rooms are made with `NewRoom(phase)` and placed from `get_PlanTopology(level, phase)`, so they are Existing without the read-only `ROOM_PHASE`; a room in the wrong phase fails that building. Live fixes from the P4 smoke: walls and roof are put in the target phase and a plan view of the level (phase set) is made before the topology is read, because `NewRoom(room, circuit)` fails with "Cannot find view for the room" otherwise; circuits are picked by trying the free ones nearest the room point (`PlanTopology` has no point lookup) and kept only when `IsPointInRoom`.
- `kit/key_schedule_fill.cs`: positional method for new rows (insert, rename unmatched to `~tmp<i>`, assign CSV row i to element i), so filling 3 then 5 rows names C01-C05 and leaves none blank. Update-in-place by key is kept.
- `kit/qa_counts.cs` (new): toposolid, subdivision, room, roof and sheet counts as JSON; `expect` fails on any drop (compile fix from the live smoke: `Room` is `Autodesk.Revit.DB.Architecture.Room`). `qa/MODEL.md` and `subdiv_tiled.cs`: never delete SketchPlanes in bulk.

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
