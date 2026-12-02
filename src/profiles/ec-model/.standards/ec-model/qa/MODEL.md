# Model QA (existing-conditions model)

Run it before every issue and record the results in `model/REVIEW.md`. Pair it with the sheet checklist in `.standards/project-core/qa/CHECKLIST.md`.

- **Sources:** every element has `EC_Source` and `EC_Confidence`. Spot-check ten elements against the manifest ids they cite.
- **Conflicts:** every conflict row has a model decision and an `EC_ConflictIds` tag on the affected elements.
- **Position:** footprints sit within `EC_PositionTol_ft` of the survey or lidar source. Check a few at the corners of the site, not only the middle.
- **Heights:** eave and ridge match the lidar values within the stated tolerance, or the element says why not.
- **Levels and datum:** ground elevation and level heights are in the project datum from `crs`.
- **Parameters:** `EC_*` parameters are bound on every category in `params/bindings.json`; none are blank on modeled elements. Sites with a permit register fill `EC_PermitNo`, `EC_PermitRecord`, `EC_PlanType`, `EC_PermitConf` and `EC_TypeConf` (text, same category set as `EC_BuildingId`).
- **Counts:** building, unit and sheet counts equal the plan (`MODEL-PLAN.md`) or the difference is logged.
- **No bulk SketchPlane deletes:** toposolid sketch planes belong to the toposolid; deleting every `SketchPlane` deletes the host toposolid and its subdivisions. Delete only planes you made.
- **Survival counts:** run `kit/qa_counts.cs` (toposolids, subdivisions, rooms, roofs, sheets) after each kit step, saving the JSON, and pass the previous file as `expect` on the next run. Any drop fails.
- **Warnings:** `bim revit warning list` is clean or every remaining warning is explained in `model/LOG.md`.
- **Context:** context-only elements have `EC_Context` set and are not counted in site totals.
- **Backups:** the saved model's sha256 is in `model/MODEL.sha256`.
