#!/usr/bin/env bash
# Rebuild the sheet title block and project template, then (optionally) issue a test sheet and render it.
#
#   build.sh --instance <id> [--layout ansi-b|arch-d|<layout.json>] [--out <dir>] [--year 2026] [--templates <dir>] [--test]
#
# Paths are relative to this script (TP-1): layouts come from this folder, output goes to ./out unless --out is given.
# Pin a Revit you launched yourself (`bim revit launch --new`); never one you did not start. Every exec uses
# --instance and --timeout 300 --dismiss-stale-dialogs. Needs bash, python (3), bim on PATH.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && { pwd -W 2>/dev/null || pwd; })"   # pwd -W gives a mixed-style path under git-bash, which Revit needs
INSTANCE="" LAYOUT="ansi-b" OUT="$HERE/out" YEAR="2026" TEMPLATES="" TEST=0
while [ $# -gt 0 ]; do
  case "$1" in
    --instance) INSTANCE="${2:?--instance needs a value}"; shift 2 ;;
    --layout) LAYOUT="${2:?--layout needs a value}"; shift 2 ;;
    --out) OUT="${2:?--out needs a value}"; shift 2 ;;
    --year) YEAR="${2:?--year needs a value}"; shift 2 ;;
    --templates) TEMPLATES="${2:?--templates needs a value}"; shift 2 ;;
    --test) TEST=1; shift ;;
    -h|--help) sed -n '2,9p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "build.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done
[ -n "$INSTANCE" ] || { echo "build.sh: --instance <id> is required (bim revit instances)" >&2; exit 2; }
case "$LAYOUT" in
  ansi-b|arch-d) LAYOUT_FILE="$HERE/layout-$LAYOUT.json" ;;
  *) LAYOUT_FILE="$LAYOUT" ;;
esac
[ -f "$LAYOUT_FILE" ] || { echo "build.sh: layout not found: $LAYOUT_FILE" >&2; exit 2; }
PY="$(command -v python3 || command -v python)"
mkdir -p "$OUT"

FAMILY="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["family"])' "$LAYOUT_FILE")"
ARGS="{\"layout\":\"$LAYOUT_FILE\",\"out\":\"$OUT\",\"year\":\"$YEAR\""
[ -z "$TEMPLATES" ] || ARGS="$ARGS,\"templates\":\"$TEMPLATES\""
ARGS="$ARGS}"

# Read exec's JSON lines; print results; fail unless every result is ok.
res() { "$PY" -c "
import json,sys
ok=True
for line in sys.stdin:
    try: j=json.loads(line)
    except Exception: continue
    if 'event' in j: continue
    j.pop('_usage',None); print(json.dumps(j)[:1500])
    r=j.get('result') if isinstance(j.get('result'),dict) else j
    ok = ok and j.get('ok',False) and r.get('ok',True)
sys.exit(0 if ok else 1)"; }
run_exec() { bim revit exec --instance "$INSTANCE" --timeout 300 --dismiss-stale-dialogs "$@" 2>&1 | res; }

run_exec --allow-no-doc --no-transaction --file "$HERE/titleblock.cs" --args-json "$ARGS"
run_exec --allow-no-doc --no-transaction --file "$HERE/project_template.cs" --args-json "$ARGS"
EC="$(cd "$HERE/.." && { pwd -W 2>/dev/null || pwd; })"
run_exec --allow-no-doc --no-transaction --file "$EC/revit/template.cs" \
  --args-json "{\"rte\":\"$OUT/$FAMILY.rte\",\"bindings\":\"$EC/params/bindings.json\",\"params\":\"$EC/params/EC_SharedParams.txt\"}"
echo "build.sh: phases and the seed legend are UI steps (the API cannot create them). Open $OUT/$FAMILY.rte in the instance, then:"
echo "  exec: uiApp.PostCommand(RevitCommandId.LookupPostableCommandId(PostableCommand.Phases));  then  python $EC/revit/phases_ui.py <pid>"
echo "  exec: ...PostableCommand.Legend;  then  python $EC/revit/phases_ui.py <pid> --legend \"EC Legend\"   (needs: uv run --with pywinauto)"
echo "  save the document as EC-Template-<year>.rte (exec doc.SaveAs)."
rm -f "$OUT"/*.0[0-9][0-9][0-9].rfa "$OUT"/*.0[0-9][0-9][0-9].rte

if [ "$TEST" = 1 ]; then
  RVT="$OUT/test-$(date +%H%M%S).rvt"
  run_exec --allow-no-doc --no-transaction --file "$HERE/new_project.cs" \
    --args-json "{\"rte\":\"$OUT/$FAMILY.rte\",\"rvt\":\"$RVT\"}"
  SHEETS="$("$PY" -c 'import json,sys; d=json.load(open(sys.argv[1])); d["layout"]=sys.argv[2]; print(json.dumps(d))' "$HERE/test/sample-sheet.json" "$LAYOUT_FILE")"
  run_exec --file "$HERE/fill_sheet.cs" --args-json "$SHEETS"
  bim revit sheet export --instance "$INSTANCE" --sheets A-001 --out "$OUT/test-A-001.pdf" 2>&1 | res
  echo "render: uv run --no-project --with pypdfium2 --with pillow python <project>/.standards/project-core/kit/render_pdf.py $OUT/test-A-001.pdf"
fi
