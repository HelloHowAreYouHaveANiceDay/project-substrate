---
name: ec-model-build
description: "Use when building an existing-conditions Revit model."
---

# Existing-conditions model build (public drawings + lidar via bim revit exec)

**TL;DR:** Build site, then one prototype per plan type, then copies, then sheets, serially in one managed Revit instance. Write the pitfalls that apply into the project BRIEF so every slice sees them. Read `revit-via-bim` first for the exec rules.

## Order of work
Lidar and footprints, then reference intake, then `new_project.cs` from the template build, then site, prototypes, copies, sheets, export, QA (`sheet-set-qa`). Log each step in `model/LOG.md`.

## Site
- **Paving subdivisions:** a toposolid subdivision from one huge auto-digitised polygon can hang Revit. Simplify each polygon to under about 200 vertices, create them one at a time (`--rollback` first, save between batches), and skip and log any that still hang. A cut polygon recreated as one piece hangs the same way: tile it.
- **Site plan views:** set the view range to the site's real elevation. A range left at level 0 shows only the toposolid.
- **Property line:** the API has no property-line create, so draw a draped DirectShape polyline. Its area should match the county GIS geometry, not the assessor acreage; they often differ by 10% or more. Log that as a records conflict with both values, not a modeling error.
- **Slabs vs ground:** slabs sit inside the toposolid; expect one overlap warning per building. Joining floors to the toposolid can hang Revit, so hide the toposolid in building views and sections.
- **Coordinates:** put State Plane E/N on the project base point. Shared coordinates read back from Revit are rotated by grid convergence. Print coordinates on sheets from prep data or model-local values, never from the shared read-back.
- **Phases** cannot be created or renamed through the API. Ship them in the template, or drive the Phasing dialog once and log it.

## Prototypes and copies
- Build one prototype per plan type with every element keyed in Comments (`S<n>:<building>:<key>`). Copy it to each placement with a documented local frame (origin corner, long axis +Y, rotation from grid north). Check each copy's bbox min Z minus finished floor equals the prototype's for the same key.
- **Equal ground elevations put copies on the wrong level:** nudge duplicate levels by +0.01 ft before copying, then assert every keyed element sits on its own building's level.
- **Level-overload placement adds the level elevation:** `NewFamilyInstance(xyz, sym, level, ...)` takes Z relative to the level; an absolute Z doubles it.
- **Profile (gable) walls** need their base offset set to the plate, or the triangle sits on the floor.
- **Elevation and section views** look along +BasisZ: compare each with the drawing and swap if it shows the opposite side.
- **Orientation is unknowable from roofs alone.** Lidar and aerials fix footprint and azimuth, not which side has the entries. Take it from site-plan tags, else a stated convention, and flag each such building with a conflict id because a wrong call mirrors it.
- **Room areas vs sheet areas:** sheet areas are usually out-to-out. Net room sums land about 88-91% of them, so write acceptance against gross or wall-centre areas.
- **Duplicate marks:** keep the schedule mark as the Type Mark and give instances unique marks.
- **Blank-parameter walls coinciding with keyed walls** are usually window infill nested in a hosted window. Revit will not delete them; copy the parameters from the parent instead of deleting. Delete only true duplicates.

## Families vs proxies
When real families replace DirectShape proxies, swap in place: same transform, parameters copied, proxy deleted. Tell the slice it is a swap, not invented geometry. Evidence for what is installed, strongest first: closeout package, post-bid board items, contractor photos, energy-compliance installation certificates, news and county photos, a site visit. Performance specs with "or equal" name no brand.

## Sheet graphics
- Light, print-friendly site templates: no hillshade, white ground, thin grey contours with labelled index lines, light-grey paving, buildings in solid colour by type with a black outline, halftone trees.
- Rotate each building's plan, RCP and roof views so the building is orthogonal on the sheet, then use 1/4 in (3/16 minimum).
- Hide site categories (property line, fences, subdivisions, massing) in building views with a filter, or site lines read as stray walls.
- Each building sheet gets a small key plan. Unit plans use a room colour scheme with a key; tags at least 3/32 in on paper.
- Lineweights: property line heavy dash-dot, building outlines medium-heavy, paving and fences thin, contours fine grey, trees halftone. Building labels get a white mask.
- Trees are a real crown-on-trunk planting family sized from lidar, never cylinders.
- Look at the contact sheet yourself. If it reads as a draft, add a graphics-polish slice before export.

## Issue export
- The deliverable is a packed bim.pdf (sidecars embedded, `bim pdf bim validate` clean), never a plain PDF. Only 2D sheets need sidecars.
- The exporter emits pages in sheet-number order. Reorder with a post-step script (cover, G, C, A), rebuild bookmarks and page labels, then pack and validate.
- Copy the model from its sha-verified backup, the families and the PDF to the delivery share with a README (Revit version, EPSG, "not a survey", date). Verify the model's sha256 after copying.
- Mark `-internal` and `-shareable` versions when the reference package holds internal-only imagery.

## Review renders
Hide topography and planting in per-building review plans. Shaded 3D shows subdivisions fighting the toposolid; that is display only, so judge geometry from the hidden-line twin.

## Lessons from a second site (generic)
- **Reference check:** run the vendored `.standards/project-core/reference/check_reference.py` inside the project, not a template copy elsewhere; template copies can lag the standard's allowed root files.
- **Project setup:** `node substrate.mjs new <dir> --type ec-model --name <N>`; both `<dir>` and `--name` are required.
- **Long fetches:** lidar and imagery fetches can exceed the dispatcher's default 300 s driver deadline. Set `BIM_DRIVER_TIMEOUT_SECS=3600` in the run environment until the dispatcher raises it for those calls.
- **Non-rectangular buildings are common** (a fifth or more of a typical stock). A rectangle over-covers them by tens of percent. Plan each Z-shaped or irregular building up front: shape, unit count, party wall at the reflex pair (or an area-bisecting cut across the long axis), one room point per side, gable per wing for Z, flat roof at the eave for irregular outlines.
- **Never delete SketchPlanes in bulk.** Toposolid sketch planes belong to the toposolid; deleting them deletes the host and its subdivisions. Count toposolids, subdivisions, rooms, roofs and sheets before and after any cleanup; any drop is a stop.
- **API behaviour (Revit 2026):** a TextNote has no Comments parameter, so mark owned notes by a dedicated text type. `EditFamily` and `LoadFamily` need no open transaction, so run them with `--no-transaction` and keep `ViewSheet.Create` in a normal exec. In a dry run read every value before `RollBack()`, and roll back in the catch only when the sub-transaction status is Started. `ROOM_PHASE` is read-only: place rooms from `get_PlanTopology(level, phase)` circuits, or keep a plan view in the target phase active, and verify the phase after the build.
- **Key schedules:** an in-place update can leave rows blank when the schedule already has rows. Insert the needed rows, rename every key element to a temporary name, then assign CSV row i to element i in collector order.
- **`paramcheck` `by_category`** counts only blank elements, so a clean model returns `{}`; that is a pass.
- **Export:** `bim revit export --out <absolute path>` (not `--output`), with `--sheets` and `--order` for sheets outside a set. A 3D `export-image` at 2000 px takes about 180 s; pass `--timeout`.
- **Sheet text:** the disclaimer must not claim drawings when the reference holds none. Label the first issue export "ISSUE 1", not DRAFT.
- **Sheet craft:** a legend lists only what its view shows, view titles stay short enough not to wrap, and crops keep a margin so site edges are not cut.

## Lessons from a third site (generic)
- **Preconditions are machine-checked, not prose.** `bim <verb> --help` prints JSON: check for `"name": "<arg>"` in it, never grep for the literal `--<flag>` (a card that did so stopped falsely). Once `kit/preflight.py` ships (ec-model 1.1.3), a plan's precondition is "preflight reports ok:true".
- **Write openings as sequence strings.** In the plan, give each elevation (front AND rear) one string read off the source, one character per opening, `|` = party wall (`front: W W D W | W D W W`). A single bay plus "repeat per bay" loses the mirror about the party wall, and an unlisted rear door is never built. State the head as sill + family height (a 3 ft window on a 3 ft sill heads at 6 ft). The openings slice renders one elevation next to the source page and vision-checks that the sequence matches; the QA slice repeats the check.
- **Sheet text:** hide trees above the section box and print the scale on 3D sheets. Say on the sheet when the source site plan is rotated, and note where a register prints raw lidar values but the model uses the type median.
- **Schedules:** a schedule row can't be shorter than 0.167 in, so plan a long register across two sheets.
- **Scanned sources:** with no OCR, render pages at zoom 3 or more and read them with vision; cite the page.
- **Permit portals keyed to former parcel numbers:** search by address and each neighbouring number, reset the form between queries, and parse permit descriptions into a building register with the permit id as each value's source.
- **Template gaps seen so far (fixed by the next template build):** the title block may still carry old static disclaimer text, there is no no-title viewport type, and door/window subcategory line colours may be green. Check them on a fresh project before building sheets.
