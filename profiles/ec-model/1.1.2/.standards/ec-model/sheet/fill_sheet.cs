// Sheets: create or refresh sheets and write their per-sheet values.
//
//   bim revit exec --instance <id> --file fill_sheet.cs --args-json '{"layout":"<layout.json>","sheets":[
//     {"number":"A-001","name":"Site plan","project":"...","site":"...","data":["line", ...],
//      "date":"2026-11-02","scale":"1\" = 40'-0\""}]}'
//
// Runs inside exec's transaction on the active document, which should have been started from the built template (it
// carries the title block and the text types). If the text types are missing they are created from layout.styles
// (TP-2), and if the title block family is missing it is loaded from args.rfa (the family file build.sh made).
// Idempotent: a sheet that exists keeps its viewports; only the text notes this script wrote are deleted and rewritten.
// Ownership is by TYPE: a TextNote has no Comments parameter in Revit 2026, so the script writes with dedicated types named
// "<prefix>fill-<style>" (ec-fill-small ...), created from the layout styles. Other notes on the sheet, e.g. view titles with an "ec-" type, are kept.
// args.firm is NOT handled here (EditFamily needs no open transaction): run sheet/set_firm.cs with --no-transaction first.
// args.disclaimer_sources (standard.json sheet.disclaimer_sources; default "public records, lidar and aerial imagery") fills the layout's
// "disclaimer" field; a sheet entry may carry its own full "disclaimer" text instead.
// scale "auto": the common scale of the sheet's viewports (1" = N'-0" or 1:N), "AS NOTED" when they differ or none. Values live on the SHEET because Revit cannot create
// parameter-bound labels in a family.
using System.IO;
using System.Text.Json;

Func<string, string> A = k => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
if (A("firm") != "") return new { ok = false, error = "firm-not-supported", hint = "run sheet/set_firm.cs with --no-transaction (EditFamily cannot run inside exec's transaction), then fill_sheet.cs without args.firm" };
string layoutPath = A("layout");
if (layoutPath == "" || !args.ContainsKey("sheets")) return new { ok = false, error = "args.layout and args.sheets are required" };
if (doc == null) return new { ok = false, error = "no active document" };
var L = JsonDocument.Parse(File.ReadAllText(layoutPath)).RootElement;
// nested args arrive as .NET objects, not JSON text: re-serialize before parsing
var sheetsArg = JsonDocument.Parse(JsonSerializer.Serialize(args["sheets"])).RootElement;
Func<double, double> FT = i => i / 12.0;
string prefix = L.TryGetProperty("text_prefix", out var tp) ? tp.GetString() : "ec-";

string family = L.GetProperty("family").GetString();
Func<FamilySymbol> findSym = () => new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType()
    .Cast<FamilySymbol>().FirstOrDefault(s => s.FamilyName == family);
var sym = findSym();
if (sym == null && A("rfa") != "" && File.Exists(A("rfa"))) { Family lf; doc.LoadFamily(A("rfa"), out lf); sym = findSym(); }
if (sym == null) return new { ok = false, error = "titleblock-not-in-document", hint = "start the project from the built template, or pass args.rfa (the .rfa from build.sh)" };
if (!sym.IsActive) sym.Activate();

// text types: reuse, or create from the layout's styles when the project does not have them yet
var types = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>()
    .Where(x => x.Name.StartsWith(prefix)).ToDictionary(x => x.Name.Substring(prefix.Length), x => x.Id);
var created = new List<string>();
var baseType = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().First();
foreach (var p in L.GetProperty("styles").EnumerateObject()) {
    if (types.ContainsKey(p.Name)) continue;
    var s = p.Value;
    var nt = baseType.Duplicate(prefix + p.Name) as TextNoteType;
    nt.get_Parameter(BuiltInParameter.TEXT_FONT).Set(s.GetProperty("font").GetString());
    nt.get_Parameter(BuiltInParameter.TEXT_SIZE).Set(FT(s.GetProperty("pt").GetDouble() * s.GetProperty("cap").GetDouble() / 72.0));
    nt.get_Parameter(BuiltInParameter.TEXT_STYLE_BOLD).Set(s.GetProperty("bold").GetBoolean() ? 1 : 0);
    var c = s.GetProperty("rgb");
    nt.get_Parameter(BuiltInParameter.LINE_COLOR).Set(c[0].GetInt32() + c[1].GetInt32() * 256 + c[2].GetInt32() * 65536);
    try { nt.get_Parameter(BuiltInParameter.TEXT_BACKGROUND).Set(1); } catch { }
    types[p.Name] = nt.Id; created.Add(prefix + p.Name);
}

// owned types: notes written by this script use "<prefix>fill-<style>"; that type is the ownership mark (TextNote has no Comments)
const string TAG = "ec-fill";
var fillTypes = new Dictionary<string, ElementId>();
foreach (var p in L.GetProperty("styles").EnumerateObject()) {
    string fname = prefix + "fill-" + p.Name;
    var have = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().FirstOrDefault(x => x.Name == fname);
    if (have == null) { have = (doc.GetElement(types[p.Name]) as TextNoteType).Duplicate(fname) as TextNoteType; created.Add(fname); }
    fillTypes[p.Name] = have.Id;
}
var fillIds = new HashSet<ElementId>(fillTypes.Values);
string disclaimerSources = A("disclaimer_sources") != "" ? A("disclaimer_sources") : "public records, lidar and aerial imagery";

var S = L.GetProperty("strip");
double x0 = S.GetProperty("x0").GetDouble(), x1 = S.GetProperty("x1").GetDouble(), pad = S.GetProperty("pad").GetDouble();
var rows = new Dictionary<string, JsonElement>();
foreach (var r in L.GetProperty("rows").EnumerateArray()) rows[r.GetProperty("id").GetString()] = r;

Func<ViewSheet, string> autoScale = sh => {
    var sc = sh.GetAllViewports().Select(id => (doc.GetElement(id) as Viewport)).Where(vp => vp != null)
        .Select(vp => (doc.GetElement(vp.ViewId) as View)).Where(v => v != null).Select(v => v.Scale).Distinct().ToList();
    if (sc.Count != 1) return "AS NOTED";
    int n = sc[0];
    return n % 12 == 0 ? "1\" = " + (n / 12) + "'-0\"" : "1:" + n;
};
var done = new List<object>();
foreach (var s in sheetsArg.EnumerateArray()) {
    string number = s.GetProperty("number").GetString();
    var sheet = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>()
        .FirstOrDefault(v => v.SheetNumber == number);
    bool createdSheet = false;
    if (sheet == null) { sheet = ViewSheet.Create(doc, sym.Id); sheet.SheetNumber = number; createdSheet = true; }
    if (s.TryGetProperty("name", out var nm)) sheet.Name = nm.GetString();

    var owned = new FilteredElementCollector(doc, sheet.Id).OfClass(typeof(TextNote)).Cast<TextNote>()
        .Where(n => fillIds.Contains(n.GetTypeId()))
        .Select(n => n.Id).ToList();
    if (owned.Count > 0) doc.Delete(owned);

    int written = 0;
    foreach (var fp in L.GetProperty("fields").EnumerateObject()) {
        string text;
        if (s.TryGetProperty(fp.Name, out var v))
            text = v.ValueKind == JsonValueKind.Array
                ? string.Join("\r", v.EnumerateArray().Select(e => e.GetString()))
                : v.GetString();
        else if (fp.Name == "disclaimer")
            text = "Built from " + disclaimerSources + " as retrieved; every element carries a source and a confidence. Verify in the field before use.";
        else continue;
        if (fp.Name == "scale" && text == "auto") text = autoScale(sheet);
        if (string.IsNullOrEmpty(text)) continue;
        var fdef = fp.Value;
        var r = rows[fdef.GetProperty("row").GetString()];
        double left = x0, right = x1;
        if (r.TryGetProperty("split", out var sp)) {
            int col = fdef.TryGetProperty("col", out var c) ? c.GetInt32() : 0;
            if (col == 0) right = sp.GetDouble(); else left = sp.GetDouble();
        }
        double yTop = r.GetProperty("y1").GetDouble() - fdef.GetProperty("dy").GetDouble();
        var o = new TextNoteOptions(fillTypes[fdef.GetProperty("style").GetString()]) { HorizontalAlignment = HorizontalTextAlignment.Left };
        var note = TextNote.Create(doc, sheet.Id, new XYZ(FT(left + pad), FT(yTop), 0), FT(right - left - 2 * pad), text, o);
        written++;
    }
    done.Add(new { number, id = sheet.Id.ToString(), created = createdSheet, replaced = owned.Count, written });
}
return new { ok = true, titleBlock = family, textTypesCreated = created, owner = TAG, sheets = done };
