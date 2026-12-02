# Project rules for every agent

1. **The BRIEF wins.** `BRIEF.md` outranks every other file in the project. If a slice card, plan or note disagrees with it, follow the BRIEF and log the conflict.
2. **Reference is immutable.** Never edit, rename, re-encode or delete a file under `reference/`. Intake adds a file plus a manifest row (`check_reference.py --fill-hashes` fills the hash cell once). Derived files go in `work/`.
3. **One fact, one source.** Every number you put in the model or on a sheet cites a manifest id (and a sheet or page). When two sources disagree, record a conflict row, say which one you used and why, and never resolve it silently.
4. **Say what is assumed.** A missing value gets a documented default, flagged as assumed. Never a silent default, and never invented geometry without a source.
5. **Pin the Revit instance.** Start with `bim revit instances`. Launch your own, and pass `--instance <id>` on every call. See `AGENTS.revit-safety.md`.
6. **Scripts are files.** Anything longer than a few lines lives under `model/scripts/` or `work/scripts/`, named for the step. Run with `exec --timeout 300`. A timeout is not a hang: check `bim revit instances` for `busy` and count elements before restarting.
7. **Dry run first.** A script that creates more than 20 elements runs once with rollback before the real run, and is idempotent (a second run changes nothing).
8. **Finish clean.** Save, run `warning list`, then quit the instance you launched. Back up the model with a sha256.
9. **Log every run.** Append one entry per run to `model/LOG.md`: what ran, counts, defects found and fixed, open issues.
10. **Run the gate.** `node .standards/check.mjs` before you commit. The commit message says what changed and why.
11. **No private data in shared places.** Names, addresses, parcel numbers, people and host paths stay in this project's own repo. They never go into the substrate or any public repo.
