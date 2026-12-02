# Design QA

Run it before every issue and record the results in `model/REVIEW.md`. Pair it with the sheet checklist in `.standards/project-core/qa/CHECKLIST.md`.

- **Standard:** `node .standards/check.mjs` is green and `standard.json` pins the vendored `design-project` version.
- **Frame:** every sheet of `sheet.set` has exactly one title block of the standard family; none of `frame.replaces` remain.
- **Strip:** nothing a view or annotation draws runs into the reserved strip; each exception is a waiver with a reason.
- **Stamp (if used):** the stamp panel is filled on every sheet and sits inside the strip.
- **Waivers:** each `gate.waivers` entry still applies; fixed ones are deleted.
- **Options:** every decision made since the last issue has a `DESIGN-OPTION.md`.
- **Markups:** every round is closed: each row done, or declined with a reason.
- **Warnings:** `bim revit warning list` is clean or each remaining warning is explained in `model/LOG.md`.
- **Export:** media box and raster count per page (`check_export.py`), and a second export gives equal page hashes.
