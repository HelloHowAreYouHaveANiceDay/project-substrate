# BUILD-BRIEF: <project> <what is being built>

Every build slice reads this first. **It wins over the slice card bodies and over the plan.** The plan wins over the research files. `BRIEF.md` still applies.

## 1. Fixed facts
- CRS and vertical datum: <EPSG code, datum, units>. Local model coordinates = <CRS> minus <origin E, N>; z = <datum>.
- True north relative to project north: <angle, direction>.
- Revit version: <year>; template: <name, or none>. Sheet size and orientation: <size>.
- Phases: <list>. Counts the model must agree with: <list, with the source of each>.

## 2. Paths
| Path | What |
|---|---|
| `model/rvt/<NAME>.rvt` | the ONLY working model |
| `model/backups/` | post-slice backups with `.sha256` |
| `model/scripts/` | every exec script, named `s<n>_<what>` |
| `model/prep/` | derived data (CSV, JSON, GeoJSON), conflicts and sources registers |
| `model/renders/S<n>/` | review PNGs and contact sheets |
| `model/out/` | PDFs (smoke, draft, issue) |
| `model/LOG.md` | append-only slice log |

## 3. Session rules (Revit)
1. One Revit, one slice. Start with `bim revit instances`; quit a stale instance this project launched; never touch any other.
2. Launch with `bim revit launch --new --revit-version <year>`, log the pid, and pass `--instance <id>` on every call.
3. Open the model with an exec (`--allow-no-doc --no-transaction`), not `bim revit open --activate`. If the exec errors, check `bim revit status` before re-running.
4. Scripts are files. A script creating more than 20 elements runs once with `--rollback` first.
5. Save after every script that changes the model. Before quitting: save, export warnings, quit.
6. If Revit hangs (`bim revit health` fails twice, 60 s apart): restart the instance, re-open, replay from the last saved script.

## 4. End of every slice (in this order)
1. Save, export warnings, quit the instance.
2. Copy the model to `model/backups/<NAME>_S<n>_<ts>.rvt`; write the sha256 of both and assert they are equal. Delete Revit's auto-backups.
3. Append to `model/LOG.md`: the slice, the pid, scripts run in order, element counts by category, conflicts appended, review renders, backup and sha256, open issues.
4. Commit scripts, prep data, LOG and docs. Backups, renders and out/ are ignored.
5. Complete the card with a short summary and the contact sheet as an artifact. Commit WIP early.

## 5. Review renders
- Create review views named `S<n>-<what>`. Export plans at 2400 px; for section-boxed 3D views use an exec with `ImageExportOptions`.
- Pair every shaded 3D tile with a hidden-line duplicate and judge shape from the hidden-line one.
- Tile everything into one `contact.png` with a label per tile. Look at it, and write what you checked and what you fixed into the LOG.
- Compare model against source at the same scale and orientation before judging.

## 6. Sheet QA
Use `.standards/project-core/qa/CHECKLIST.md`.

## 7. Data and conflict rules
- Every element a slice creates gets a source (manifest id plus sheet) and a confidence. Run the slice's param check before the end steps; blank count must be 0.
- Choosing between sources follows the plan's trust tiers. Each choice appends a conflict row; the id goes on the element. No source means a documented default, flagged assumed.
- Every number read from a drawing goes into `prep/` with its sheet.

## 8. Never
- Never touch an instance the slice did not launch, or write outside the project (except scratch).
- Never edit `reference/`. Never delete a conflict row (set its status).
- Never import DWG or mesh geometry. Never invent geometry without a source.
- Never place internal-only imagery on an issued sheet.
- Never quit a Revit instance before saving.
- Never use shell heredocs to run Python in unattended runs: write a script file.

## 9. Owner decisions after planning
<dated list; each wins over the plan>
