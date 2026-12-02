# design-project

The overlay for single-building design and design-development (DD) projects: a standard schema (stamp optional), firm defaults,
rules D1-D7, skeleton and NEXT.md, templates (STANDARDS-PLAN, DESIGN-OPTION, MARKUP-ROUND), the design QA checklist and
agent rules. It reuses the `project-core` Revit scripts and ships no stamp scripts.

## 0.1.1

- Privacy scrub: a private project id is removed from `RULES.md` (reworded to a generic phrase). No behaviour change.
  Released 0.1.0 is immutable and still carries the old wording.

## 0.1.0

- First release: `schema/standard.schema.json`, `firm.json`, `export/check_design.py`, `RULES.md`, `qa/DESIGN.md`,
  `agents/AGENTS.design-project.md`, `templates/`, `skeleton/`.
