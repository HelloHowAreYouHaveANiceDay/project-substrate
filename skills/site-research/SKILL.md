---
name: site-research
description: "Use when researching a site's records, drawings or data."
---

# Site research (records, drawings, measured data)

**TL;DR:** Collect every public source that describes a property's buildings and site, store originals under `reference/` with terms and trust tier, reconcile conflicts explicitly, then say how much of an existing-conditions model the sources support.

## Procedure
1. **Identify the property.** Owner, parcel number and the program that runs it, from the county GIS or assessor. Geocoders often snap to the road centerline, so take coordinates from the parcel polygon, never a geocoded point.
2. **Search agendas for documents.** For public owners, search board and council agenda systems with `site:<agenda host> "<street address>"`, then the program and project names. Cover sheets list attachments. Look for drawing sets, project manuals, construction-manager proposals, rehab lists and RFPs (often with site-map exhibits). Agenda hosts migrate: an older system can stop at one meeting while later years sit on another host with no index.
3. **Check every adjacent jurisdiction.** City, county, state and utility bodies each hold different records (fee waivers, utility hookups, grant resolutions, environmental exemptions).
4. **Find reports a records request could get.** A rehab list that cites a needs assessment means a building-by-building condition report exists. Closeout packages (approved submittals, O&M manuals, as-builts) are the strongest evidence of what is installed. A contract that lists as-builts as a deliverable is the hook for a request. Requests are drafts in `work/notes/`; the owner sends them; the letter as sent goes to `reference/records/`.
5. **Get measured data** (see Sources below). Select lidar tiles by intersecting the bbox of the parcel polygon, never a point or guessed centroid: a point 1.5 km off returns tiles that look plausible and miss the site.
6. **Reconcile conflicts.** List every conflicting count or id with its source; never pick one silently. Unit counts differ across documents. Before calling a footprint-vs-lidar disagreement a placement error, compute the offset vector over all buildings: a near-constant shift is a dataset registration offset, so keep the lidar positions and log the shift.
7. **Identify unexplained clusters** in the lidar or footprint register from the current aerial before modeling them. A parcel polygon can contain neighbouring uses (a mobile-home park, a storage lot). Model them as labelled context massing and leave them out of unit totals.

## Sources by kind
- **Lidar:** the USGS 3DEP product API (`tnmaccess.nationalmap.gov/api/v1/products?bbox=<w,s,e,n>&datasets=Lidar%20Point%20Cloud%20(LPC)`) returns LAZ tiles. Take a newer and an older tile when both exist, to find additions and removals. Older tiles often carry only classes 1 and 2: derive roofs from an nDSM mask (more than 5 ft above the DEM, single return, smooth) and expect outlines good to about 2 ft, enough to place and count buildings, not to separate near-identical plan types.
- **Coordinates:** look up the county's own State Plane zone; zones split inside regions. Put the EPSG in `BRIEF.md` so every slice uses the same one.
- **Footprints:** Overture or Microsoft building footprints, kept where more than 50% of the area is inside the parcel.
- **Parcels:** the county ArcGIS parcel layer. A parcel lookup by address often misses county-run sites; query by parcel number, then neighbours by bbox, since one site can span several parcels with unrelated housing on them. Its zoning, use and hazard attributes often conflict with state maps: list them as conflicts.
- **Imagery:** NAIP (0.6 m, newest year can lag), dated Esri Wayback captures (bracket when a building appeared; internal reference only), UCSB FrameFinder for historic flights (film-only eras are a recorded gap), street-level imagery through a real browser session (panoramas often do not render headless; gated interior roads are uncovered). News photos are often the only elevations: internal only.
- **Permits:** county permit portals list permits per address with unit areas, PV, service size and revisions. Search neighbouring street numbers too.
- **Bid packages** on the county site can hold full design sets. Check them before drafting a records request for plans.

## Terms rules
Every item carries `terms` (public-domain, public-record, open-licence, internal-only, confidential, unknown) and a tier T1 measured > T2 GIS/ortho > T3 drawings/specs > T4 permits/records > T5 news/oblique. `unknown` counts as internal. Internal-only items never reach an issued sheet or a shareable package.

## Feasibility answer format
A percentage per discipline, then three groups: model well (with LOD), approximate (LOD 100), cannot model. End with an effort guess and the next sources that would raise the percentage. Bid sets are not as-builts.

## Pitfalls
- Government sites behind bot walls return an HTML page saved under a `.pdf` name. Check the first bytes are `%PDF-`.
- Scratch downloads are pruned. Copy originals into `reference/` first, then cite them (see `reference-intake`).
- An owner-quoted count is a source to log, not a fact.

## Worked example (synthetic)
A parcel at a made-up address in a fictional town. The county layer gives a 2.1 ac polygon; the assessor says 1.7 ac. Log both under conflict `C01` with the sources, model to the GIS polygon, and note why. Lidar tiles are chosen by the polygon bbox; footprints show a constant 4 ft shift against lidar, logged as registration offset `C02`.
