# Next steps

The order for a new existing-conditions model. Tick them off; the BRIEF still wins.

1. **Fill in `BRIEF.md`** and `model/standards/standard.json` (`crs`, `firm`, `sheet.set`).
2. **Lidar and site data.** Derive terrain, footprints and eave/ridge heights into `work/` (never into `reference/`).
3. **Reference intake.** Put source documents under `reference/`, one manifest row each, then `check_reference.py . --fill-hashes`. Use `templates/PRA.md` for records requests.
4. **Model plan.** Copy `.standards/ec-model/templates/MODEL-PLAN.md` to `model/MODEL-PLAN.md` and fill it in.
5. **Template.** Build the title block and project template from `.standards/ec-model/sheet/` (`build.sh`), then create the project from it (`new_project.cs`).
6. **Build the model** in slices, with a dry run first and a `model/LOG.md` line per run.
7. **Sheets.** `fill_sheet.cs` writes the per-sheet words; export; `check_export.py`.
8. **QA.** `.standards/ec-model/qa/MODEL.md` and `.standards/project-core/qa/CHECKLIST.md`; record results in `model/REVIEW.md`.

Gate at every step: `node .standards/check.mjs`.
