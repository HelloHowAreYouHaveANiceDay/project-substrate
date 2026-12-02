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
#    (3a: a Z outline with 2 units goes through prep_buildings --shape auto -> polygon, 2 room points, built with 2 rooms;
#     3b: dry:true on 2 rects -> made 0, areas reported, element count unchanged; 3c: every smoke room is in phase Existing;
#     3d: kit/qa_counts.cs saves the counts)
#    (3e: openings_from_module.cs on the 2-unit 45 degree rect: 'W W D W | W D W W' -> 8 openings, doors symmetric about the party wall, dry first, rerun skipped;
#     2b: check.cs static-text-drift = 0 and no 'drawings'/'lidar' note in the title block family; 2: inventory diffed against tests/fixtures/rte-1.1.3-inventory.json, --write-fixture rewrites it)
# 4. kit/key_schedule_fill.cs: a 3-row CSV -> 3 key elements in EC Conflicts, then a 5-row CSV -> C01..C05, no blank ECK_* cell
# 4b. sheet/set_firm.cs, then sheet/fill_sheet.cs twice on Z-999 with one foreign note: 2nd run replaced == 1st run written,
#     the foreign note survives
# 5. kit/plan_section.cs: the 45 degree building and the axis-aligned one; right_u and up_w must be > 0.9, view_dir_z > 0.5
# 6. qa_counts --expect (no drops), warnings list, save. Fails (exit 1) on the first red step. Every exec uses --timeout 300 --dismiss-stale-dialogs.
# Needs bash, python (3), bim on PATH. Not a CI job: it needs Revit.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && { pwd -W 2>/dev/null || pwd; })"
REPO="$(cd "$HERE/.." && { pwd -W 2>/dev/null || pwd; })"
EC="$REPO/src/profiles/ec-model/.standards/ec-model"
INSTANCE="" OUT="" WRITE_FIXTURE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --instance) INSTANCE="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    --write-fixture) WRITE_FIXTURE=1; shift ;;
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
# 1.1.3: the permit parameters, the no-title viewport type, black door/window subcategory colours; the whole inventory is
# diffed against the committed fixture (--write-fixture rewrites it from this run, after a deliberate .rte rebuild)
need "{'EC_PermitNo','EC_PermitRecord','EC_PlanType','EC_PermitConf','EC_TypeConf'} <= set(r['params_bound'])"
need "'EC-NoTitle' in r['viewport_types']"
need "len(r['subcat_colors']) > 0 and all(c == '0,0,0' for c in r['subcat_colors'].values())"
cp "$OUT/last.json" "$OUT/inventory-run.json"

step "2b title block static text (check.cs static-text-drift, no baked note)"
FAMILY="$("$PY" -c "import json,sys;print(json.load(open(sys.argv[1]))['family'])" "$EC/sheet/layout-ansi-b.json")"
rev "$HERE/smoke/probe.cs" "{\"mode\":\"titletexts\",\"family\":\"$FAMILY\"}" --no-transaction
need "len(r['texts']) > 0 and not any('drawings' in t.lower() or 'lidar' in t.lower() for t in r['texts'])"
cp "$OUT/last.json" "$OUT/title-texts.json"
mkdir -p "$OUT/proj/model/standards"
printf '{"layout":"ansi-b","sheet":{"set":[]}}' > "$OUT/proj/model/standards/standard.json"
PC="$REPO/src/profiles/project-core/.standards/project-core"
rev "$PC/revit/check.cs" "{\"spec\":\"$OUT/proj/model/standards/standard.json\",\"layout\":\"$EC/sheet/layout-ansi-b.json\",\"scripts\":\"$PC/revit\"}" --no-transaction
need "not [d for d in r['drift'] if d['item'] == 'static-text-drift']"
cp "$OUT/last.json" "$OUT/check-static.json"
"$PY" "$HERE/smoke/smoke_helper.py" inventory-diff "$OUT/inventory-run.json" "$OUT/title-texts.json" "$OUT/check-static.json" "$REPO/tests/fixtures/rte-1.1.3-inventory.json" ${WRITE_FIXTURE:+--write}

step "3 shells from footprints"
"$PY" "$HERE/smoke/synthetic_buildings.py" "$OUT/in.json"
# polygon rows need shapely: use the python if it has it, else uv
if "$PY" -c "import shapely" 2>/dev/null; then "$PY" "$EC/kit/prep_buildings.py" "$OUT/in.json" "$OUT/rows.json"
else uv run --no-project --with shapely python "$EC/kit/prep_buildings.py" "$OUT/in.json" "$OUT/rows.json"; fi
# 3a: the Z (T4, 2 units, no shape given) must come out of --shape auto as a polygon with one room point per unit
"$PY" -c "
import json,sys
rows={r['id']:r for r in json.load(open(sys.argv[1]))}
z=rows['T4']
ok=z['shape']=='polygon' and len(z['room_pts'])==2 and len(z['party'])==1 and bool(z.get('shape_reason')) and rows['T2']['shape']=='rect'
print('check: Z auto -> polygon, 2 room points, 1 party wall; rect stays rect ->', ok, z.get('shape_reason'))
sys.exit(0 if ok else 1)" "$OUT/rows.json"
# 3b: dry run on the 2 rects: reads areas, rolls back, nothing left behind
rev "$HERE/smoke/probe.cs" '{"mode":"count"}'
BEFORE=$("$PY" -c "import json;print(json.load(open('$OUT/last.json'))['result']['total'])")
rev "$EC/kit/shell_from_footprint.cs" "{\"input\":\"$OUT/rows.json\",\"ids\":\"T1,T2\",\"dry\":true}"
need "r['dry'] is True and r['made'] == 0 and not r['fails'] and len(r['res']) == 2 and all(b['area'] and min(b['area']) > 0 for b in r['res'])"
rev "$HERE/smoke/probe.cs" '{"mode":"count"}'
need "r['total'] == $BEFORE"
rev "$EC/kit/shell_from_footprint.cs" "{\"input\":\"$OUT/rows.json\"}"
need "r['made'] == 4 and not r['fails'] and all(abs(b['ridgeErr']) < 0.05 for b in r['res'] if b['id'] not in ('T3','T4')) and [b['rooms'] for b in r['res'] if b['id'] == 'T4'] == [2]"
# 3c: rooms land in phase Existing on a fresh .rte project
rev "$HERE/smoke/probe.cs" '{"mode":"rooms"}'
need "set(r['phases']) == {'Existing'} and r['phases']['Existing'] >= 5"
# 3d: what must never drop from here on
rev "$EC/kit/qa_counts.cs" '{}'
"$PY" -c "import json,sys;json.dump(json.load(open(sys.argv[1]))['result'], open(sys.argv[2],'w'))" "$OUT/last.json" "$OUT/counts-after-shells.json"
need "r['ok'] and r['counts']['roofs'] >= 4 and r['counts']['rooms'] >= 5"
# T3 (L shape): the roof must meet the walls at the eave: no gap, and it slopes (the old polygon path left a flat slab at ridge height)
rev "$HERE/smoke/roof_check.cs" '{"bid":"T3","ground":100,"eave":9,"ridge":15}'
need "r['gap'] <= 0.05 and r['roofMinRel'] <= 0.5 and r['roofMaxRel'] <= 6.05 and r['sloped']"

step "3e openings from a module sequence (T1: 2 units, 45 degrees; 'W W D W | W D W W')"
OPARGS="\"bid\":\"T1\",\"front\":\"-0.70711,0.70711\",\"module\":{\"front\":\"W W D W | W D W W\"},\"families\":{\"W\":\"EC-Window 4030\",\"D\":\"EC-Door 3070\"},\"sill_ft\":{\"W\":3.0,\"D\":0.0},\"source\":\"smoke\",\"confidence\":\"drawn\""
rev "$HERE/smoke/probe.cs" '{"mode":"count"}'
BEFORE_OP=$("$PY" -c "import json;print(json.load(open('$OUT/last.json'))['result']['total'])")
rev "$EC/kit/openings_from_module.cs" "{$OPARGS,\"dry\":true}"
need "r['dry'] is True and not r['fails'] and sum(r['perSide'].values()) == 8"
rev "$HERE/smoke/probe.cs" '{"mode":"count"}'
need "r['total'] == $BEFORE_OP"
rev "$EC/kit/openings_from_module.cs" "{$OPARGS}"
need "r['perSide']['front'] == 8 and r['placed'].get('D') == 2 and r['placed'].get('W') == 6 and not r['noHost'] and not r['fails']"
rev "$HERE/smoke/probe.cs" '{"mode":"openings","prefix":"OP:T1:"}'
# the doors read along the wall (unit vector of the 45 degree long axis) must mirror about the party wall at the building centre (500,800)
"$PY" -c "
import json,math,sys
items=json.load(open(sys.argv[1]))['result']['items']
u=(math.cos(math.radians(45)), math.sin(math.radians(45)))
along=lambda i:(i['x']-500)*u[0]+(i['y']-800)*u[1]
d=sorted(along(i) for i in items if 'Door' in i['fam'])
ok=len(items)==8 and len(d)==2 and abs(d[0]+d[1])<0.05 and d[0]<0<d[1]
print('check: 8 openings, 2 doors symmetric about the party wall', [round(x,2) for x in d], '->', ok)
sys.exit(0 if ok else 1)" "$OUT/last.json"
# a rerun is a no-op (rerun-safe)
rev "$EC/kit/openings_from_module.cs" "{$OPARGS}"
need "'skipped' in r and r['ok']"


step "4 key schedule fill"
printf 'Key Name,ECK_Topic,ECK_Choice,ECK_Status\nC01,Roof pitch,6 in 12,Assumed\nC02,"Plate height, ft",9.0,Measured\nC03,Party wall position,Midpoint,Inferred\n' > "$OUT/conflicts.csv"
rev "$EC/kit/key_schedule_fill.cs" "{\"schedule\":\"EC Conflicts\",\"csv\":\"$OUT/conflicts.csv\"}"
need "r['created'] == 3 and r['rows'] == 3"
# rerun with 5 rows (2 new): the positional method must name C01..C05 and leave no ECK_* blank (0 -> 3 alone passed while 18 rows failed)
printf 'Key Name,ECK_Topic,ECK_Choice,ECK_Status\nC01,Roof pitch,6 in 12,Assumed\nC02,"Plate height, ft",9.0,Measured\nC03,Party wall position,Midpoint,Inferred\nC04,Door swing,Inward,Assumed\nC05,Ridge height,15 ft,Measured\n' > "$OUT/conflicts5.csv"
rev "$EC/kit/key_schedule_fill.cs" "{\"schedule\":\"EC Conflicts\",\"csv\":\"$OUT/conflicts5.csv\"}"
need "r['rows'] == 5"
rev "$HERE/smoke/probe.cs" '{"mode":"keys","schedule":"EC Conflicts"}'
need "sorted(x[0] for x in r['rows'] if x and x[0].startswith('C0')) == ['C01','C02','C03','C04','C05'] and all(c.strip() for x in r['rows'] if x and x[0].startswith('C0') for c in x)"

step "4b sheets: set_firm, fill_sheet twice with a foreign note"
LAYOUT="$EC/sheet/layout-ansi-b.json"
rev "$EC/sheet/set_firm.cs" "{\"layout\":\"$LAYOUT\",\"firm\":\"Smoke Design\"}" --no-transaction
SHEETS='[{"number":"Z-999","name":"Smoke sheet","project":"Smoke project","site":"Smoke site","data":["line one","line two"],"date":"2026-01-01","scale":"auto"}]'
rev "$EC/sheet/fill_sheet.cs" "{\"layout\":\"$LAYOUT\",\"sheets\":$SHEETS}"
need "r['sheets'][0]['created'] and r['sheets'][0]['written'] >= 5 and r['sheets'][0]['replaced'] == 0"
W1=$("$PY" -c "import json;print(json.load(open('$OUT/last.json'))['result']['sheets'][0]['written'])")
rev "$HERE/smoke/probe.cs" '{"mode":"addnote","sheet":"Z-999"}'
rev "$EC/sheet/fill_sheet.cs" "{\"layout\":\"$LAYOUT\",\"sheets\":$SHEETS}"
need "not r['sheets'][0]['created'] and r['sheets'][0]['replaced'] == $W1 and r['sheets'][0]['written'] == $W1"
rev "$HERE/smoke/probe.cs" '{"mode":"notes","sheet":"Z-999"}'
need "r['foreign'] == 1"

step "5 plan sections"
rev "$EC/kit/plan_section.cs" '{"bid":"T1","azimuth":45,"cut":4,"depth":12,"margin":10}'
need "r['right_u'] > 0.9 and r['up_w'] > 0.9 and r['view_dir_z'] > 0.5 and r['hidden'] > 0"
rev "$EC/kit/plan_section.cs" '{"bid":"T2","azimuth":0,"cut":4,"depth":12,"margin":8,"scale":48}'
need "r['right_u'] > 0.9 and r['up_w'] > 0.9 and r['view_dir_z'] > 0.5"

step "6 counts did not drop, warnings, save"
rev "$EC/kit/qa_counts.cs" "{\"expect\":\"$OUT/counts-after-shells.json\"}"
need "r['ok'] and not r['drops']"
rev "$HERE/smoke/warnings.cs" "{}" --no-transaction
rev "$HERE/smoke/save.cs" "{}" --no-transaction
echo; echo "smoke: all steps green. Quit the instance you launched (bim revit quit --instance $INSTANCE)."
