// sheetset.cs -- rebuild the issue set "EC-ISSUE" (a Revit ViewSheetSet) from standard.json sheet.set.
//
//   bim revit exec --instance <id> --file .standards/ec-model/revit/sheetset.cs --args-json \
//     '{"spec":"<project>/model/standards/standard.json","name":"EC-ISSUE","dry":false}'
//
// The sheet set is what a print/export run selects, so it must equal sheet.set, in order: every sheet listed (by number)
// that exists in the model goes in; a listed sheet that does not exist yet is "planned" and reported, not an error. An
// existing set of the same name is deleted and recreated (idempotent). Runs in exec's transaction; "dry":true (or
// --rollback) leaves the model unchanged. Reply: {ok, name, sheets, planned, extra} where extra = sheets in the model that
// are not in sheet.set (they are not added).
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
if (A("spec") == "") return new { ok = false, error = "args.spec is required: the path of model/standards/standard.json" };
string setName = A("name") == "" ? "EC-ISSUE" : A("name");
// sheet.set lives in the project standard or in the firm file it extends: follow `extends` until a sheet.set is found
JsonElement Find(string path) {
    var root = JsonDocument.Parse(File.ReadAllText(path)).RootElement.Clone();
    if (root.TryGetProperty("sheet", out var sh) && sh.TryGetProperty("set", out var st) && st.GetArrayLength() > 0) return st;
    if (root.TryGetProperty("extends", out var ex) && ex.ValueKind == JsonValueKind.String)
        return Find(Path.GetFullPath(Path.Combine(Path.GetDirectoryName(Path.GetFullPath(path)), ex.GetString())));
    return root.TryGetProperty("sheet", out var sh2) && sh2.TryGetProperty("set", out var st2) ? st2 : default;
}
var setEl = Find(A("spec"));
var wanted = setEl.ValueKind == JsonValueKind.Array
    ? setEl.EnumerateArray().Select(x => x.ValueKind == JsonValueKind.String ? x.GetString() : x.GetProperty("number").GetString()).ToList()
    : new List<string>();
var sheets = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>().Where(s => !s.IsPlaceholder).ToList();
var byNumber = sheets.ToDictionary(s => s.SheetNumber, s => s);
var present = wanted.Where(n => byNumber.ContainsKey(n)).ToList();
var planned = wanted.Where(n => !byNumber.ContainsKey(n)).ToList();
var extra = sheets.Select(s => s.SheetNumber).Where(n => !wanted.Contains(n)).OrderBy(n => n, StringComparer.Ordinal).ToList();

var pm = doc.PrintManager;
pm.PrintRange = PrintRange.Select;
var vss = pm.ViewSheetSetting;
var old = new FilteredElementCollector(doc).OfClass(typeof(ViewSheetSet)).Cast<ViewSheetSet>().FirstOrDefault(v => v.Name == setName);
if (old != null) { vss.CurrentViewSheetSet = old; vss.Delete(); }
if (present.Count > 0) {
    var vs = new ViewSet();
    foreach (var n in present) vs.Insert(byNumber[n]);
    vss.CurrentViewSheetSet.Views = vs;
    vss.SaveAs(setName);
}
return new { ok = true, name = setName, sheets = present, planned, extra, replaced = old != null };
