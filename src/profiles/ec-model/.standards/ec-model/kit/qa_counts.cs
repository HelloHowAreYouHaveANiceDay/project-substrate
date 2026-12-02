// qa_counts.cs -- count what a slice must never lose (toposolids, subdivisions, rooms, roofs, sheets) and optionally fail on a drop.
// Run it before and after every kit step that deletes or rebuilds elements; a bulk delete of SketchPlanes once took the host
// toposolid and its subdivisions with it, and nothing noticed until a later milestone.
//
//   bim revit exec --instance <id> --file kit/qa_counts.cs --args-json '{}'
//   bim revit exec --instance <id> --file kit/qa_counts.cs --args-json '{"expect":"<prev.json>"}'
//
// args: expect (path to a previous run's JSON, either the whole result or just its "counts" object; optional)
// result: { ok, counts: { toposolids, subdivisions, rooms, roofs, sheets }, drops: [ "<key>: <before> -> <now>" ] }
//   ok is false when any count is lower than in the expect file. Increases are fine. Read only: it changes nothing.
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
int N(BuiltInCategory c) => new FilteredElementCollector(doc).OfCategory(c).WhereElementIsNotElementType().GetElementCount();

var counts = new SortedDictionary<string, int> {
    ["toposolids"] = N(BuiltInCategory.OST_Toposolid),
    ["subdivisions"] = N(BuiltInCategory.OST_Subdivision),
    ["rooms"] = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType().Cast<Autodesk.Revit.DB.Architecture.Room>().Count(r => r.Area > 0),
    ["roofs"] = N(BuiltInCategory.OST_Roofs),
    ["sheets"] = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).GetElementCount(),
};

var drops = new List<string>();
if (A("expect") != "") {
    if (!File.Exists(A("expect"))) return new { ok = false, error = "expect file not found: " + A("expect") };
    var prev = JsonDocument.Parse(File.ReadAllText(A("expect")).TrimStart('\uFEFF')).RootElement;
    if (prev.ValueKind == JsonValueKind.Object && prev.TryGetProperty("counts", out var pc)) prev = pc;
    foreach (var kv in counts) {
        if (!prev.TryGetProperty(kv.Key, out var pv) || pv.ValueKind != JsonValueKind.Number) { drops.Add(kv.Key + ": missing in expect file"); continue; }
        if (kv.Value < pv.GetInt32()) drops.Add(kv.Key + ": " + pv.GetInt32() + " -> " + kv.Value);
    }
}
return new { ok = drops.Count == 0, counts, drops };
