# Existing-conditions model rules

These add to `AGENTS.project.md` and `AGENTS.revit-safety.md`. The BRIEF still wins.

1. **Plan before geometry.** `MODEL-PLAN.md` lists scope, sources, levels of detail and the slices. Do not model what the plan does not name.
2. **Lidar, then reference, then model.** Derive footprints and heights first, intake the reference files with manifest rows, then build. `NEXT.md` has the order.
3. **Sources and confidence on every element** (`EC_Source`, `EC_Confidence`). Say what is assumed.
4. **Conflicts are rows, not edits.** When two sources disagree, add a conflict, pick one for the model, and tag the elements.
5. **Standard is data.** Edit `model/standards/standard.json`, not the checks. `node .standards/check.mjs` must pass before a commit.
6. **The title block is the layout.** Change `sheet/layout-*.json` (a project copy), rebuild the template, and never draw a second frame.
7. **Check before issuing.** Run `qa/MODEL.md` and the sheet checklist, export, then `check_export.py`.
8. **No private data in the substrate.** Site names, addresses, parcel numbers and people stay in the project repo.
