# Model plan: <NAME>

Written after the research synthesis and before any geometry. The BRIEF wins over this file.

## Scope
<what is modeled (buildings, site, context) and what is explicitly out>

## Sources and confidence
| Topic | Source (manifest id) | Confidence | Notes |
|---|---|---|---|
| | | measured / drawn / inferred / assumed | |

## Level of detail
<LOD per element class; what stays a mass, what gets openings, what gets interiors>

## Conflicts to carry
<conflict ids, the decision for the model, who confirms on site>

## Coordinates and datum
<EPSG, vertical datum, project base point, origin offset per layout>

## Families and products
<generic families used, installed-product records to bind (`EC_Manufacturer` etc.)>

## Phasing
<existing, demolished, remodel phases and how they map to `EC_RemodelPhase`>

## Sheet set
<sheet numbers and names in issue order (`sheet.set`), with planned sheets marked; no `:` in sheet names, Revit rejects it. Set the firm name once with `sheet/set_firm.cs --no-transaction`, and `sheet.disclaimer_sources` in standard.json (default "public records, lidar and aerial imagery"; say "drawings" only if the reference has some). Export with `bim revit export --out <dir>` (not `--output`); a sheet outside a set needs `--sheets` plus `--order`>

## Slices
<numbered build slices, each with its inputs, output and check>

## Risks and open questions
