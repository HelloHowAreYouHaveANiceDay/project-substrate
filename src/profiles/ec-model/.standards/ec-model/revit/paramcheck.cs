// paramcheck.cs -- READ-ONLY: elements whose EC_Source or EC_Confidence is blank (rule E6), per category.
//
//   bim revit exec --instance <id> --no-transaction --file .standards/ec-model/revit/paramcheck.cs \
//     --args-json '{"bindings":"<.standards/ec-model/params/bindings.json>","max_rows":15}'
//
// Walks the categories that params/bindings.json binds EC_Source to (OST_Subdivision included: toposolid sub-divisions are the usual
// miss, so they are checked as Toposolid elements that have a host). A category name that does not resolve to a
// BuiltInCategory is listed under unresolved, never skipped silently. Without args.bindings a fixed set is used.
// Top-level elements only: nested family instances ride on their super component. Reply:
// {ok, blank, by_category: {name: n}, rows: [first max_rows], unresolved: [...]}; ok = blank == 0.
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
int maxRows = int.TryParse(A("max_rows"), out var mr) ? mr : 15;
var names = new List<string> { "OST_Walls", "OST_Floors", "OST_Roofs", "OST_GenericModel", "OST_Topography", "OST_Subdivision", "OST_Rooms" };
if (A("bindings") != "") {
    var b = JsonDocument.Parse(File.ReadAllText(A("bindings"))).RootElement;
    // only the categories EC_Source is bound to: sheets and Project Information carry other EC_* parameters, not EC_Source
    names = b.GetProperty("parameters").EnumerateArray().Where(p => p.GetProperty("name").GetString() == "EC_Source")
        .SelectMany(p => p.GetProperty("categories").EnumerateArray().Select(c => c.GetString())).Distinct().ToList();
}
var cats = new List<BuiltInCategory>(); var unresolved = new List<string>();
foreach (var n in names) {
    if (Enum.TryParse<BuiltInCategory>(n, out var bic)) cats.Add(bic);
    else if (n == "OST_Subdivision") cats.Add(BuiltInCategory.OST_Toposolid); // sub-divisions are Toposolid elements with a host
    else unresolved.Add(n);
}
var rows = new List<string>(); var byCat = new Dictionary<string, int>(); int blank = 0;
foreach (var cat in cats.Distinct()) {
    foreach (var e in new FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType()) {
        if (e is FamilyInstance f && f.SuperComponent != null) continue;
        var s = e.LookupParameter("EC_Source"); var c = e.LookupParameter("EC_Confidence");
        bool bad = s == null || c == null || string.IsNullOrEmpty(s.AsString()) || string.IsNullOrEmpty(c.AsString());
        if (!bad) continue;
        blank++;
        var cn = e.Category == null ? cat.ToString() : e.Category.Name;
        byCat[cn] = byCat.ContainsKey(cn) ? byCat[cn] + 1 : 1;
        if (rows.Count < maxRows)
            rows.Add(e.Id.Value + " " + e.GetType().Name + " " + cn + " " + e.Name + " EC_Source=" + (s == null ? "no-param" : "'" + s.AsString() + "'")
                + " EC_Confidence=" + (c == null ? "no-param" : "'" + c.AsString() + "'"));
    }
}
return new { ok = blank == 0, blank, by_category = byCat, rows, unresolved };
