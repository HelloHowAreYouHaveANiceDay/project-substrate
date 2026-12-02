// Sheets: create or refresh sheets and write their per-sheet values.
//
//   bim revit exec --instance <id> --file fill_sheet.cs --args-json '{"layout":"<layout.json>","sheets":[
//     {"number":"A-001","name":"Site plan","project":"...","site":"...","data":["line", ...],
//      "date":"2026-11-02","scale":"1\" = 40'-0\""}]}'
//
// Runs inside exec's transaction on the active document, which should have been started from the built template (it
// carries the title block and the text types). If the text types are missing they are created from layout.styles
// (TP-2), and if the title block family is missing it is loaded from args.rfa (the family file build.sh made).
// Idempotent: a sheet that exists keeps its viewports; only the text notes this script wrote (tagged "ec-fill" in their Comments) are deleted and
// rewritten; other notes on the sheet, e.g. view titles with an "ec-" type, are kept.
// args.firm: the firm name; when given, the title block family's static "FIRM NAME" text is replaced (EditFamily + reload).
// scale "auto": the common scale of the sheet's viewports (1" = N'-0" or 1:N), "AS NOTED" when they differ or none. Values live on the SHEET because Revit cannot create
// parameter-bound labels in a family.
using System.IO;
using System.Text.Json;

Func<string, string> A = k => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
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

var S = L.GetProperty("strip");
double x0 = S.GetProperty("x0").GetDouble(), x1 = S.GetProperty("x1").GetDouble(), pad = S.GetProperty("pad").GetDouble();
var rows = new Dictionary<string, JsonElement>();
foreach (var r in L.GetProperty("rows").EnumerateArray()) rows[r.GetProperty("id").GetString()] = r;

const string TAG = "ec-fill";
string firm = A("firm"); bool firmSet = false;
if (firm != "" && firm != "FIRM NAME") {
    Document fd = null;
    try {
        fd = doc.EditFamily(sym.Family);
        using (var ft = new Transaction(fd, "firm name")) {
            ft.Start();
            foreach (var tn in new FilteredElementCollector(fd).OfClass(typeof(TextNote)).Cast<TextNote>().Where(n => n.Text.Trim() == "FIRM NAME").ToList()) { tn.Text = firm; firmSet = true; }
            ft.Commit();
        }
        if (firmSet) fd.LoadFamily(doc, new FamilyLoadOptions());
    } catch (Exception ex) { return new { ok = false, error = "firm-name-failed", detail = ex.Message }; }
    finally { if (fd != null) fd.Close(false); }
    sym = findSym(); if (sym != null && !sym.IsActive) sym.Activate();
}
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
        .Where(n => { var c = n.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS); return c != null && c.AsString() == TAG; })
        .Select(n => n.Id).ToList();
    if (owned.Count > 0) doc.Delete(owned);

    int written = 0;
    foreach (var fp in L.GetProperty("fields").EnumerateObject()) {
        if (!s.TryGetProperty(fp.Name, out var v)) continue;
        string text = v.ValueKind == JsonValueKind.Array
            ? string.Join("\r", v.EnumerateArray().Select(e => e.GetString()))
            : v.GetString();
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
        var o = new TextNoteOptions(types[fdef.GetProperty("style").GetString()]) { HorizontalAlignment = HorizontalTextAlignment.Left };
        var note = TextNote.Create(doc, sheet.Id, new XYZ(FT(left + pad), FT(yTop), 0), FT(right - left - 2 * pad), text, o);
        note.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(TAG);
        written++;
    }
    done.Add(new { number, id = sheet.Id.ToString(), created = createdSheet, replaced = owned.Count, written });
}
return new { ok = true, titleBlock = family, textTypesCreated = created, firmSet, sheets = done };

class FamilyLoadOptions : IFamilyLoadOptions {
    public bool OnFamilyFound(bool familyInUse, out bool overwriteParameterValues) { overwriteParameterValues = true; return true; }
    public bool OnSharedFamilyFound(Family sharedFamily, bool familyInUse, out FamilySource source, out bool overwriteParameterValues) { source = FamilySource.Family; overwriteParameterValues = true; return true; }
}
