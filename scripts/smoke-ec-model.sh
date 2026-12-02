#!/usr/bin/env bash
# End-to-end smoke for the ec-model profile on a REAL Revit (BUILD-BRIEF R-1: pin an instance you launched yourself).
#
#   scripts/smoke-ec-model.sh --instance <id> --out <dir> [--name smoke]
#
# 1. node substrate.mjs new <out>/project --type ec-model       (from the released profiles)
# 2. bim site lidar tiles --help                                 (B2 probe)
# 3. new_project.cs from the released .rte -> model/rvt/<name>.rvt (activated)
# 4. three sheets (G-000, C-100, A-201) via fill_sheet.cs, one plan view on A-201 (scripts/smoke/smoke_view.cs)
# 5. check.cs ok:true; apply.cs twice -> changed: []; sheetset.cs; paramcheck.cs
# 6. bim revit export --sheets G-000,C-100,A-201 --order ... (packed); bim pdf page labels --from-bookmarks;
#    bim pdf bim validate; bim pdf set check; check_export.py
# Every Revit call pins --instance and uses --timeout 300 --dismiss-stale-dialogs. Fails (exit 1) on the first red step.
# Needs bash, node >= 20, uv, bim >= 0.40.1 on PATH.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && { pwd -W 2>/dev/null || pwd; })"
REPO="$(cd "$HERE/.." && { pwd -W 2>/dev/null || pwd; })"
INSTANCE="" OUT="" NAME="smoke"
while [ $# -gt 0 ]; do
  case "$1" in
    --instance) INSTANCE="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    --name) NAME="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,16p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "smoke: unknown argument $1" >&2; exit 2 ;;
  esac
done
[ -n "$INSTANCE" ] && [ -n "$OUT" ] || { echo "smoke: --instance and --out are required" >&2; exit 2; }
mkdir -p "$OUT"; OUT="$(cd "$OUT" && { pwd -W 2>/dev/null || pwd; })"
P="$OUT/project"
PY="$(command -v python3 || command -v python)"
step() { echo; echo "== $*"; }
# j <json-lines-on-stdin>: print the last result object; fail when it is not ok
j() { "$PY" -c "
import json,sys
last=None
for line in sys.stdin:
    try: o=json.loads(line)
    except Exception: continue
    if 'event' in o: continue
    last=o
if last is None: print('no result'); sys.exit(1)
last.pop('_usage',None); print(json.dumps(last)[:1800])
r=last.get('result') if isinstance(last.get('result'),dict) else last
sys.exit(0 if last.get('ok',True) is not False and r.get('ok',True) is not False else 1)"; }
rev() { bim revit exec --instance "$INSTANCE" --timeout 300 --dismiss-stale-dialogs "$@" 2>&1 | j; }

step "1 substrate new"
node "$REPO/substrate.mjs" new "$P" --type ec-model --name "$NAME"
( cd "$P" && node .standards/check.mjs )
mkdir -p "$P/model/rvt" "$P/model/out"

step "2 B2 probe: bim site lidar tiles --help"
bim site lidar tiles --help | "$PY" -c "import json,sys; d=json.load(sys.stdin); print(d['name'])"

step "3 new project from the released .rte"
rev --allow-no-doc --no-transaction --file "$P/.standards/ec-model/sheet/new_project.cs" \
  --args-json "{\"rte\":\"$P/.standards/ec-model/revit/EC-Template-2026.rte\",\"rvt\":\"$P/model/rvt/$NAME.rvt\"}"

step "4 sheets G-000, C-100, A-201 + one plan on A-201"
"$PY" "$HERE/smoke/smoke_helper.py" set-standard "$P/model/standards/standard.json"
SHEETS="$("$PY" "$HERE/smoke/smoke_helper.py" sheets "$P/.standards/ec-model/sheet/layout-ansi-b.json")"
rev --file "$P/.standards/ec-model/sheet/fill_sheet.cs" --args-json "$SHEETS"
rev --file "$HERE/smoke/smoke_view.cs" --args-json '{"sheet":"A-201"}'

step "5 check / apply x2 / sheetset / paramcheck"
SPEC="$P/model/standards/standard.json"
rev --no-transaction --file "$P/.standards/project-core/revit/check.cs" --args-json "{\"spec\":\"$SPEC\"}" | tee "$OUT/check.json"
"$PY" "$HERE/smoke/smoke_helper.py" assert-reply "$OUT/check.json" ok
rev --file "$P/.standards/project-core/revit/apply.cs" --args-json "{\"spec\":\"$SPEC\"}" | tee "$OUT/apply1.json"
"$PY" "$HERE/smoke/smoke_helper.py" assert-reply "$OUT/apply1.json" ok
rev --file "$P/.standards/project-core/revit/apply.cs" --args-json "{\"spec\":\"$SPEC\"}" | tee "$OUT/apply2.json"
"$PY" "$HERE/smoke/smoke_helper.py" assert-reply "$OUT/apply2.json" noop
rev --file "$P/.standards/ec-model/revit/sheetset.cs" --args-json "{\"spec\":\"$SPEC\",\"name\":\"EC-ISSUE\"}"
rev --no-transaction --file "$P/.standards/ec-model/revit/paramcheck.cs" --args-json "{\"bindings\":\"$P/.standards/ec-model/params/bindings.json\"}"
# save the model, then the warning list
bim revit save --pid "$INSTANCE" 2>&1 | j
bim revit warning list --pid "$INSTANCE" 2>&1 | head -c 1500; echo

step "6 export (packed), labels, validate, set check, check_export"
rm -rf "$OUT/export"; mkdir -p "$OUT/export"
bim revit export --instance "$INSTANCE" --sheets G-000,C-100,A-201 --order G-000,C-100,A-201 --paper-size 11x17 --out "$OUT/export" --timeout 300 2>&1 | j
PDF="$(ls "$OUT"/export/*.bimpdf | head -1)"; echo "pdf: $PDF"   # the packed package (sidecars embedded); export.pdf is the plain one
if bim pdf page labels "$PDF" --from-bookmarks --out "$OUT/labeled.bimpdf" 2>&1 | j; then :; else
  # bim-pdf 0.28.0 does not bind the hyphenated flag over RPC (Go struct field FromBookmarks has no json tag): the same labels
  # go in through --labels, built from the bookmark titles, and the step is logged as a known gap.
  echo "smoke: KNOWN GAP: 'page labels --from-bookmarks' fails on this bim-pdf; using --labels from the bookmark titles"
  bim pdf bookmark list "$PDF" > "$OUT/bookmarks.json"
  "$PY" "$HERE/smoke/smoke_helper.py" bookmark-labels "$OUT/bookmarks.json" "$OUT/labels.json"
  bim pdf page labels "$PDF" --labels "$OUT/labels.json" --out "$OUT/labeled.bimpdf" 2>&1 | j
fi
bim pdf bim validate "$OUT/labeled.bimpdf" 2>&1 | head -c 2500; echo
bim pdf set check "$OUT/labeled.bimpdf" 2>&1 | tee "$OUT/setcheck.json" | head -c 2500; echo
( cd "$P" && uv run --no-project --with pypdf python -I .standards/project-core/export/check_export.py --spec model/standards/standard.json --pdf "$OUT/labeled.bimpdf" --set ) | tee "$OUT/check_export.json"
( cd "$P" && uv run --no-project --with pymupdf python .standards/project-core/kit/render_pdf.py "$OUT/labeled.bimpdf" --out "$OUT/png" --dpi 110 ) 2>&1 | tail -3
echo; echo "SMOKE DONE: $OUT"
