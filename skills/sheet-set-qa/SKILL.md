---
name: sheet-set-qa
description: "Use when checking an issued PDF sheet set before release."
---

# Sheet-set QA (draft and issue)

**TL;DR:** Read every page as an image, run the export checker, run the checklist on every page, and record results in `model/REVIEW.md`. Nothing marked internal-only may appear in an issued PDF.

## Gate commands
- `node .standards/check.mjs` (project and reference checks).
- `uv run --no-project python .standards/project-core/export/check_export.py <pdf> --set --labels` checks sheet numbers and order against the set definition in `project.json`, page labels, media box and raster count per page.
- `--twin <second export>` proves determinism: an unchanged model gives equal page hashes.
- `--absent` fails when the application's stock default text remains on a page.
- `bim pdf bim validate <pdf>` must report no errors for a packed set.

## Looking at pages
Render pages (`bim pdf` render verbs or a rasteriser) and look at them, plus one contact sheet for the set (`.standards/project-core/kit/contact.py`). Text extraction alone misses clipped views and overlapping tags.

## Checklist (per page)
Use `.standards/project-core/qa/CHECKLIST.md`. In short: title strip filled with no stock logo or date stamp; view titles bottom-left; nothing overlapping; north arrow and scale bar on plans; tags in or beside their element and none on wall lines; legends match fills; no text under 3/32 in; lineweights in order; raster only where the standard waives it; no clipped or empty viewports; no leftover review views.

## Per set
- Sheet numbers and order match the set definition. The exporter writes pages in sheet-number order whatever the set order is, so check page 3 of the export and reorder with a post-step if needed.
- Page labels and bookmarks rebuilt after any reorder.
- Packed (sidecars embedded) and validated. Only 2D sheets need sidecars; 3D-only pages may be plain, and the log says which.

## Internal-only imagery
Imagery or photos with terms `internal-only`, `confidential` or `unknown` never appear on an issued sheet or in a shareable package. Check the reference manifest's `terms` for every image that is placed, and issue `-internal` (stamped) and `-shareable` versions when both are needed. Stamp internal versions on every page (`bim pdf stamp add`).

## Reference package
Build it from the manifest only (`.standards/project-core/reference/build_package.py`): active rows, excluded terms dropped unless `--internal`, an index page first, items by tier then date then id, the manifest attached. Output goes to `issued/`, never under `reference/`.

## Defects and markups
- Owner markups arrive as PDF annotations or an embedded marks file. Read them with a PDF library (page label, rect, content), render each marked page to see what the note points at, and write every note into a NEW fix slice with a before/after crop per markup (`MARKUPS.md`). Do not add them to a slice already running.
- Large PDFs sent by chat often never arrive. Ask for a shared-folder path or link once.

## Pitfalls
- Raster waivers are per standard (`export.raster_waivers`); a raster page elsewhere is a defect.
- A second export that differs only in a timestamp still fails `--twin`; strip the stamp in the exporter, not the checker.
