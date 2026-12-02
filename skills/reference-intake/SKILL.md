---
name: reference-intake
description: "Use when adding source files to a project's reference/."
---

# Reference intake (originals kept apart from work and issues)

**TL;DR:** What the project received goes in `reference/`, renamed once to `<yyyy-mm-dd>_<issuer>_<doc-type>_<short>.<ext>`, with one row in `reference/manifest.csv` (id, source, sha256, terms, tier). Never edited afterwards. Everything derived goes in `work/`. `check_reference.py` is the gate.

## Folder tree
```
<project>/
  reference/            ORIGINALS ONLY, immutable
    manifest.csv  standard.json
    docs/ measured/ imagery/ records/ field/ web/
  work/                 DERIVED: notes/ analysis/ extract/ scripts/
  model/                the build
  issued/               what left the office, one dated item per issue
```
Split by what the item is, not by who found it. A records-request draft is work; the letter as sent and every reply is `reference/records/`. A text extraction of a PDF is always work.

## Intake steps
1. Copy the original into the right area folder (never leave the only copy in scratch).
2. Rename: date is the document's own date (`00` for an unknown month or day, never the download date); issuer is a code from the merged standard (`self` for our own visits and requests, `unknown` only until fixed); doc-type from the standard's list (dwg, spec, rfp, agenda, minutes, permit, lidar, dem, gis, ortho, aerial, street, photo, web, pra, pra-resp, field-notes, ...); short is human-findable and keeps source ids. Lowercase kebab-case per field, at most 120 characters. Companion files (`.pgw .tfw .prj`) share the stem and take the id plus a letter (`R0088a`).
3. Add the manifest row: `R###` id (never reused), title, date, issuer, doc_type, kind, source_url (an http(s) URL, `pra:R###`, `field:<date>` or `received:<from whom>`, never a scratch path), retrieved date, local_path, terms, tier, supports, status.
4. Fill hashes once: `uv run --no-project python .standards/project-core/reference/check_reference.py . --fill-hashes`. After that sha256 and bytes are never edited.
5. Run the check without the flag and fix every error.

## Rules the checker enforces
1. Originals are immutable: sha256 must match. Restore the file, or add a new row and mark the old one `superseded`.
2. No derived files under `reference/`: scripts, model files, tooling directories, previews, crops, overlays, extractions, and filtered or clipped layers (even when they came from an API).
3. Every file has a row and every active row has its file. Byte duplicates: keep one, mark the other `duplicate` with `duplicate_of`.
4. Issuers listed as internal-only must carry terms `internal-only`, `confidential` or `unknown`. Such items never reach an issued sheet or public package.
5. A source or path under scratch is an error.
6. The manifest agrees with the file name on date, issuer and doc type, and the kind fits the area.

## Tiers and `supports`
T1 measured > T2 GIS/ortho > T3 drawings/specs > T4 permits/contracts/records > T5 news/oblique/informal. `supports` is a `;` list: `model:<element>`, `conflict:C##`, `finding:<file#section>`, `sheet:<no>`, `pra:R###`, or `-`.

## Profiles (a standard is data)
Firm profile < client mandate < project `reference/standard.json`. A project file names its parents with `extends`; later entries win. Objects merge key by key; scalars and lists replace; a key ending in `+` appends (`"internal_only_issuers+": ["<outlet>"]`). Projects normally add issuers and internal-only issuers; changing areas or the naming pattern is a firm-level change.

## Reference package
`build_package.py` turns active manifest rows into one PDF with an index (see `sheet-set-qa`).

## Adopting an existing project
Write a move map first (old path to new path or dropped, with reasons: byte duplicates, empty shells, error tiles). Copy, never move or delete, while model slices still read the old paths; cut over after the final review. Run the checker on a scratch copy before the real one.
