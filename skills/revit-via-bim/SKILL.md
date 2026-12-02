---
name: revit-via-bim
description: "Use when scripting Revit through the bim revit CLI."
---

# Driving Revit through `bim revit`

**TL;DR:** Launch your own instance, pin `--instance` on every call, dry-run with `--rollback`, keep scripts as files and idempotent, treat a timeout as "maybe still busy", and always save, list warnings, then quit.

## Instance discipline
1. `bim revit instances` first. Note which are busy and which are not yours.
2. `bim revit launch --new --revit-version <year>`; record the id it returns.
3. Pass `--instance <id>` on every later call. Never touch an instance you did not launch: a person's open session, a long-running service instance or another agent's model.
4. Open real models as a detached copy unless your slice owns the original. A read-only original is only ever opened as a copy.

## Exec patterns
- Scripts are files named for the step (`model/scripts/`). `bim revit exec --instance <id> --file <script> --timeout 300 --dismiss-stale-dialogs`.
- **Rollback first.** Any script creating or editing more than about 20 elements runs once with `--rollback`; read the counts, then run for real.
- **Idempotent apply.** Key every created element in Comments (`S<n>:<scope>:<key>`) and look the key up before creating. A second run must change nothing.
- **Timeout is not a hang.** A slow script can report dialog-blocked while Revit is still working. Before restarting check `bim revit instances` for `busy` and count the elements; restarting a busy instance drops unsaved work.
- **Dialogs.** A modal dialog blocks exec. If `bim revit health` fails twice, 60 s apart, restart, re-open and replay from the last saved script.
- **Save between batches** for long jobs. A crash then costs one batch.
- Use `--allow-no-doc --no-transaction` for scripts that open or save documents themselves. A project-creating script (`new_project.cs`) runs with no active document, so it needs both flags.

## Opening a scratch copy (detached)
```csharp
var mp = ModelPathUtils.ConvertUserVisiblePathToModelPath(src);
var oo = new OpenOptions { DetachFromCentralOption = DetachFromCentralOption.DetachAndDiscardWorksets };
var d = uiApp.Application.OpenDocumentFile(mp, oo);
d.SaveAs(dst, new SaveAsOptions { OverwriteExistingFile = true }); d.Close(false);
return uiApp.OpenAndActivateDocument(dst).Document.PathName;
```
This can return an error envelope after the save and open already succeeded. Check `bim revit status` before re-running; a re-run fails because the copy is already open.

## Placing and verifying
- Dry-run placements with `family.place ... --rollback`; read bbox, intersects and room name before the real call.
- Check facing with a script, not only a clash check: in many template families `FacingOrientation` points at the back. Confirm per family with one render and assert every instance's front points into its room.
- Wall-hosted items differ per wall; test both rotations under rollback and keep the one whose bbox z is above the requested z.
- When replacing placeholders, replay from a saved placement list so the same list can be applied to scratch first and the real model after review.

## Review images
Per-object review views (isometric, section box padded about 0.25 ft, other instances hidden) exported with a script using `ImageExportOptions` (`FitToPage`, 2400 px), then trimmed. Pair shaded with a hidden-line twin; judge shape from the hidden-line tile.

## Finishing
Save, `bim revit warning list`, back up the model with a sha256, then `bim revit quit --instance <id>`. Never quit before saving. Log counts, defects and open issues in `model/LOG.md`.

## Pitfalls
- Passing an absolute Z to a level-overload placement doubles the level elevation.
- Piping exec JSON into a report: use `.get()` for optional keys (an element outside any room drops the key).
- Parts-built families can collide on material names across the project; list the project's materials before blaming a part list when a product renders in another product's colour.
- Keep families native solids. Imported meshes give triangulated edges and no parametric size.
