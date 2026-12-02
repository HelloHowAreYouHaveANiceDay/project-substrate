# Revit safety

- **Never touch an instance you did not launch.** That includes a person's open session, a long-running service instance and any model another agent is working in. List with `bim revit instances`, launch yours with `bim revit launch --new --revit-version <year>`, and pin `--instance <id>` on every call.
- **Scratch only for smoke tests.** Probes and experiments use a scratch project under the scratch directory. A real model is opened only by the slice that owns it.
- **Back up with a hash.** Before a slice changes a model, and after it, copy the `.rvt` to `model/backups/` and record the sha256 of both. Delete Revit's auto-backups (`<name>.000N.rvt`).
- **Roll back first.** A script that creates or edits many elements runs once with `--rollback` before the real run.
- **Save, check, quit.** Save the model, export warnings (`bim revit warning list`), then quit your instance. Never quit before saving.
- **Dialogs.** A modal dialog blocks exec. Use `exec --timeout 300 --dismiss-stale-dialogs`. If `bim revit health` fails twice, 60 seconds apart, restart the instance, re-open and replay from the last saved script.
- **Read-only inputs stay read-only.** An original `.rvt` you were handed is only ever opened as a copy.
