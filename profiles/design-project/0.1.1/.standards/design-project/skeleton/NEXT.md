# Next steps

The order for a new design project. Tick them off; the BRIEF still wins.

1. **Fill in `BRIEF.md`** and `model/standards/standard.json` (`sheet.set`, `frame`, `export`).
2. **Standards plan.** Copy `.standards/design-project/templates/STANDARDS-PLAN.md` to `model/STANDARDS-PLAN.md` and fill it in.
3. **Reference intake.** Put source documents under `reference/`, one manifest row each, then `check_reference.py . --fill-hashes`.
4. **Frame.** Build the title block family and decide on a stamp panel (optional).
5. **Design options.** One `DESIGN-OPTION.md` per decision under `work/options/`.
6. **Model in slices**, `check` then `apply` with a dry run first, one `model/LOG.md` line per run.
7. **Markup rounds.** One `MARKUP-ROUND.md` per round under `work/markup/`.
8. **QA.** `.standards/design-project/qa/DESIGN.md` and `.standards/project-core/qa/CHECKLIST.md`; record results in `model/REVIEW.md`.

Gate at every step: `node .standards/check.mjs`.
