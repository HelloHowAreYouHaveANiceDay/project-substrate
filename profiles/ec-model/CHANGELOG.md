# ec-model

The existing-conditions overlay: sheet layouts (ANSI B 11x17, Arch D), the title block and template scripts, the
`EC-Template-2026.rte`, `EC_*` shared parameters, the Revit scripts (sheet set, parameter check, tiled subdivisions,
prototype copy), the lidar footprint kit, QA checklists and templates. Requires `project-core@^1`.

## Unreleased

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
