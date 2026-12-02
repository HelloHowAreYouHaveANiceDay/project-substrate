# Design-project rules

These add to `AGENTS.project.md` and `AGENTS.revit-safety.md`. The BRIEF still wins.

1. **Standards plan first.** Fill in `templates/STANDARDS-PLAN.md` (sheet size, set, frame, stamp or not) before touching the model.
2. **Standard is data.** Edit `model/standards/standard.json`, not the checks. `node .standards/check.mjs` must pass before a commit.
3. **Options are written down.** Each design option gets a `DESIGN-OPTION.md` copy under `work/options/`: the question, the options, the pick, who decided.
4. **Markup rounds are rows.** Each markup round gets a `MARKUP-ROUND.md` copy: every comment with a status and the change that closed it. Never fix a comment that isn't listed.
5. **Check, dry run, apply.** Run the core Revit `check`, then `apply` with `dry`, read the report, then apply. One line in `model/LOG.md` per run.
6. **Waivers are temporary.** A `gate.waivers` entry carries a reason and an owner decision; remove it when fixed.
7. **No stamp scripts from the substrate.** If the project stamps, the stamp scripts and config are project files.
8. **No private data in the substrate.** Names, addresses, parcel numbers and people stay in the project repo.
