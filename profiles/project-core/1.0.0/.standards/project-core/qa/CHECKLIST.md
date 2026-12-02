# Sheet QA checklist

Run it on every page of a draft set and again on the issue. Read pages as images, not only as text. Record results in `model/REVIEW.md`.

For every page:
- **Title strip:** name, number, scale and status are filled. No stock application logo or date stamp.
- **Views:** titles bottom-left, nothing overlapping the title strip or another view, each view centred in its area.
- **North arrow** (true and grid north) and **scale bar** on every plan.
- **Tags:** every room, door and window tag sits in or next to its element; none on a wall line; no `?` tags.
- **Legend:** fills match the legend sheet, and confidence colours match the confidence sheet.
- **Text and lines:** no text smaller than 3/32 in; lineweights read in order (walls heavier than fixtures, property line clear).
- **Raster:** only on the sheets the standard waives (`export.raster_waivers`).
- **Rendering:** no clipped or partly cropped views, no empty viewports, no leftover `S<n>-*` review views on sheets.
- **Imagery:** nothing marked internal-only anywhere in the issued PDF.

For the set:
- **Order and count:** sheet numbers match `sheet.set`, in order; page labels match `export.page_labels` when given (`export/check_export.py --set --labels`).
- **Media box and raster count** per page (`check_export.py` always runs these).
- **Determinism:** a second export of the unchanged model gives equal page hashes (`--twin`).
- **Stock text:** none of the application's default words remain (`--absent`).
