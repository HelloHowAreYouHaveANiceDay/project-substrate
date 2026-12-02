#!/usr/bin/env bash
# Live smoke for the ec-model 1.1.0 template and kit scripts, from the SOURCE tree, on a REAL Revit (BUILD-BRIEF R-1: pin an
# instance you launched yourself; scratch projects only).
#
#   scripts/smoke-ec-model-kit.sh --instance <id> --out <dir>
#
# 1. new_project.cs from src/.../revit/EC-Template-2026.rte -> <out>/kit-smoke.rvt (activated)
# 2. scripts/smoke/inventory.cs: wall/roof/floor types, door/window/tag/title families, the 10 ECF filters, seed schedules,
#    EC_Zone/EC_Address bound
# 3. synthetic_buildings.py -> kit/prep_buildings.py -> kit/shell_from_footprint.cs (3 buildings: one at 45 degrees, one L-shaped
#    polygon whose roof must meet the walls at the eave, checked by smoke/roof_check.cs)
# 4. kit/key_schedule_fill.cs: a 3-row CSV -> 3 key elements in EC Conflicts
# 5. kit/plan_section.cs: the 45 degree building and the axis-aligned one; right_u and up_w must be > 0.9, view_dir_z > 0.5
# 6. warnings list, save. Fails (exit 1) on the first red step. Every exec uses --timeout 300 --dismiss-stale-dialogs.
# Needs bash, python (3), bim on PATH. Not a CI job: it needs Revit.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && { pwd -W 2>/dev/null || pwd; })"
REPO="$(cd "$HERE/.." && { pwd -W 2>/dev/null || pwd; })"
EC="$REPO/src/profiles/ec-model/.standards/ec-model"
INSTANCE="" OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --instance) INSTANCE="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "smoke: unknown argument $1" >&2; exit 2 ;;
  esac
done
[ -n "$INSTANCE" ] && [ -n "$OUT" ] || { echo "smoke: --instance and --out are required" >&2; exit 2; }
mkdir -p "$OUT"; OUT="$(cd "$OUT" && { pwd -W 2>/dev/null || pwd; })"
PY="$(command -v python3 || command -v python)"
# rev <script> <args-json> [flags]: run an exec, print a short result, leave the parsed result in $OUT/last.json
rev() {
  local script="$1" a="$2"; shift 2
  bim revit exec --instance "$INSTANCE" --timeout 300 --dismiss-stale-dialogs --file "$script" --args-json "$a" "$@" > "$OUT/last.raw" 2>&1 || true
  "$PY" -c "
import json,sys
last=None
for line in open(sys.argv[1], encoding='utf-8'):
    try: o=json.loads(line)
    except Exception: continue
    if 'event' in o: continue
    last=o
if last is None: print('no result'); sys.exit(1)
last.pop('_usage',None); last.pop('changes',None); last.pop('warnings',None)
json.dump(last, open(sys.argv[2],'w'))
print(json.dumps(last)[:1500])
r=last.get('result') if isinstance(last.get('result'),dict) else last
sys.exit(0 if last.get('ok',True) is not False and r.get('ok',True) is not False else 1)" "$OUT/last.raw" "$OUT/last.json"
}
# need <python expr on r>: fail unless the expression is true for the last result
need() { "$PY" -c "
import json,sys
r=json.load(open(sys.argv[1]))['result']
ok=eval(sys.argv[2])
print('check:', sys.argv[2], '->', ok)
sys.exit(0 if ok else 1)" "$OUT/last.json" "$1"; }
step() { echo; echo "== $*"; }

step "1 new project from the .rte"
rev "$EC/sheet/new_project.cs" "{\"rte\":\"$EC/revit/EC-Template-2026.rte\",\"rvt\":\"$OUT/kit-smoke.rvt\"}" --allow-no-doc --no-transaction

step "2 template inventory"
rev "$HERE/smoke/inventory.cs" "{}"
need "{'EC-Ext 6in generic'} <= set(r['wall_types']) and {'EC-Roof gable','EC-Roof hip'} <= set(r['roof_types']) and 'EC-Floor slab 4in' in r['floor_types']"
need "{'EC-Door 3070','EC-Window 4030','EC-BuildingTag','EC Viewport Title'} <= set(r['families'])"
need "len([f for f in r['filters'] if f.startswith('ECF-')]) == 10 and {'EC Seed Schedule','EC Sheet List','EC Conflicts','EC Sources'} <= set(r['schedules'])"
need "'EC_Zone' in r['params_bound'] and 'EC_Address' in r['params_bound']"

step "3 shells from footprints"
"$PY" "$HERE/smoke/synthetic_buildings.py" "$OUT/in.json"
# polygon rows need shapely: use the python if it has it, else uv
if "$PY" -c "import shapely" 2>/dev/null; then "$PY" "$EC/kit/prep_buildings.py" "$OUT/in.json" "$OUT/rows.json"
else uv run --no-project --with shapely python "$EC/kit/prep_buildings.py" "$OUT/in.json" "$OUT/rows.json"; fi
rev "$EC/kit/shell_from_footprint.cs" "{\"input\":\"$OUT/rows.json\"}"
need "r['made'] == 3 and not r['fails'] and all(abs(b['ridgeErr']) < 0.05 for b in r['res'] if b['id'] != 'T3')"
# T3 (L shape): the roof must meet the walls at the eave: no gap, and it slopes (the old polygon path left a flat slab at ridge height)
rev "$HERE/smoke/roof_check.cs" '{"bid":"T3","ground":100,"eave":9,"ridge":15}'
need "r['gap'] <= 0.05 and r['roofMinRel'] <= 0.5 and r['roofMaxRel'] <= 6.05 and r['sloped']"

step "4 key schedule fill"
printf 'Key Name,ECK_Topic,ECK_Choice,ECK_Status\nC01,Roof pitch,6 in 12,Assumed\nC02,"Plate height, ft",9.0,Measured\nC03,Party wall position,Midpoint,Inferred\n' > "$OUT/conflicts.csv"
rev "$EC/kit/key_schedule_fill.cs" "{\"schedule\":\"EC Conflicts\",\"csv\":\"$OUT/conflicts.csv\"}"
need "r['created'] == 3 and r['rows'] == 3"

step "5 plan sections"
rev "$EC/kit/plan_section.cs" '{"bid":"T1","azimuth":45,"cut":4,"depth":12,"margin":10}'
need "r['right_u'] > 0.9 and r['up_w'] > 0.9 and r['view_dir_z'] > 0.5 and r['hidden'] > 0"
rev "$EC/kit/plan_section.cs" '{"bid":"T2","azimuth":0,"cut":4,"depth":12,"margin":8,"scale":48}'
need "r['right_u'] > 0.9 and r['up_w'] > 0.9 and r['view_dir_z'] > 0.5"

step "6 warnings, save"
rev "$HERE/smoke/warnings.cs" "{}" --no-transaction
rev "$HERE/smoke/save.cs" "{}" --no-transaction
echo; echo "smoke: all steps green. Quit the instance you launched (bim revit quit --instance $INSTANCE)."
