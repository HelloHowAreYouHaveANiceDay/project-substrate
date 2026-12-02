# Model plan: <NAME>

Written after the research synthesis and before any geometry. The BRIEF wins over this file.

## Scope
<what is modeled (buildings, site, context) and what is explicitly out>

## Sources and confidence
| Topic | Source (manifest id) | Confidence | Notes |
|---|---|---|---|
| | | measured / drawn / inferred / assumed | |

## Level of detail
<LOD per element class; what stays a mass, what gets interiors; openings go in the Openings section below>

## Openings
Written from the source elevation, not from memory. One pair of units (or one unit if the site has no pairs) per elevation, as a sequence string read left to right as seen from outside; `|` is a party wall, so a mirrored pair is written out in full. `kit/openings_from_module.cs` reads these strings as data: do not paraphrase them.

```json
{
  "front": "W W D W | W D W W",
  "rear": "L L s d s L L",
  "source": "<manifest id, page of the elevation>",
  "families": { "W": "<window family type>", "D": "<door family type>" },
  "sill_ft": { "W": 3.0, "D": 0.0 },
  "left_out": "<what the source shows that the model leaves out, and the conflict row id>",
  "extend": "<how a triplex or fourplex extends the pair: repeat the pair, or add a unit group>"
}
```

- `front:` and `rear:` are mandatory, one character per opening (`_` is an empty slot). List the rear door too; a rear elevation with no entry is a plan error.
- Head height = sill + family height, never a separate number. State the sill and the family height and derive the head (a 3 ft tall window at a 3 ft sill has a 6 ft head, not 7).
- M6 builds the openings with `openings_from_module.cs`, then renders one elevation next to the source page and checks by vision that the sequence matches (compare with source elevation). M9 repeats that check on the delivered model.

## Preconditions
Run `uv run kit/preflight.py` and require `ok:true`. It checks the bim and driver versions, the verb args, the kit files and the forbidden strings listed in the standard's `preflight` block. Do not hand-check flags: a hand-worded check gets re-read by every card.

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
<numbered build slices, each with its inputs, output and check. Every slice starts with: Precondition: `uv run kit/preflight.py` returns ok:true. The M6 slice ends with "compare with source elevation" (openings render beside the source page) and the M9 checklist repeats it>

## Risks and open questions
