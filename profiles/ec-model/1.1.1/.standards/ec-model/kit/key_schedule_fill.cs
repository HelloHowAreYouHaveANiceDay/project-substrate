// key_schedule_fill.cs -- fill a key schedule from a CSV: one key element per row, key name from column 1, the other columns
// written to the schedule's fields. Key schedule bodies cannot be written with SetCellText; rows exist only as key elements,
// and InsertRow is what makes them.
//
//   bim revit exec --instance <id> --file kit/key_schedule_fill.cs --args-json '{"schedule":"EC Conflicts","csv":"<rows.csv>"}'
//
// args: schedule (name of an existing key schedule, required) | csv (path, required) | header (default true: first CSV row
//       names the columns; they must match the schedule's field names, the key-name column may be called anything and must be
//       first) | dry (true = roll back, report only)
// CSV: comma separated, "..." quoting with "" for a quote, UTF-8, one record per line. Without a header the columns map to the
//       schedule's fields in order.
// Rerun-safe: a row whose key name already exists is updated in place; rows are only added, never deleted (extra key elements
//       are listed under surplus). One transaction; a failure rolls everything back. To get a schedule whose "blank row before
//       data" is off, duplicate a seed schedule and fill the duplicate.
using System.IO;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
if (A("schedule") == "" || A("csv") == "") return new { ok = false, error = "args.schedule and args.csv are required" };
bool dry = A("dry").ToLowerInvariant() == "true", header = A("header").ToLowerInvariant() != "false";
var sch = new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().FirstOrDefault(v => !v.IsTemplate && v.Name == A("schedule"));
if (sch == null) return new { ok = false, error = "schedule not found: " + A("schedule") };
if (!sch.Definition.IsKeySchedule) return new { ok = false, error = A("schedule") + " is not a key schedule" };

List<List<string>> Csv(string text) {
    var recs = new List<List<string>>(); var row = new List<string>(); var cur = new System.Text.StringBuilder(); bool q = false, any = false;
    for (int i = 0; i < text.Length; i++) {
        char c = text[i];
        if (q) { if (c == '"') { if (i + 1 < text.Length && text[i + 1] == '"') { cur.Append('"'); i++; } else q = false; } else cur.Append(c); continue; }
        if (c == '"') { q = true; any = true; }
        else if (c == ',') { row.Add(cur.ToString()); cur.Clear(); any = true; }
        else if (c == '\n' || c == '\r') { if (c == '\r' && i + 1 < text.Length && text[i + 1] == '\n') i++; if (any || cur.Length > 0) { row.Add(cur.ToString()); recs.Add(row); } row = new List<string>(); cur.Clear(); any = false; }
        else { cur.Append(c); any = true; }
    }
    if (any || cur.Length > 0) { row.Add(cur.ToString()); recs.Add(row); }
    return recs;
}
var recs = Csv(File.ReadAllText(A("csv")).TrimStart('\uFEFF'));
var def = sch.Definition; var fieldNames = Enumerable.Range(1, Math.Max(def.GetFieldCount() - 1, 0)).Select(i => def.GetField(i).GetName()).ToList();
var cols = header && recs.Count > 0 ? recs[0].Skip(1).ToList() : fieldNames;
var data = header && recs.Count > 0 ? recs.Skip(1).ToList() : recs;
var log = new List<string>(); var surplus = new List<string>(); int created = 0, updated = 0;
foreach (var c in cols) if (!fieldNames.Contains(c)) log.Add("column " + c + " is not a field of " + A("schedule"));

using (var t = new Transaction(doc, "key_schedule_fill " + A("schedule"))) {
    t.Start();
    try {
        var body = sch.GetTableData().GetSectionData(SectionType.Body);
        string KeyName(Element e) { var p = e.get_Parameter(BuiltInParameter.REF_TABLE_ELEM_NAME); return p == null ? "" : (p.AsString() ?? ""); }
        var existing = new FilteredElementCollector(doc, sch.Id).ToList();
        var byKey = new Dictionary<string, Element>(); foreach (var e in existing) byKey[KeyName(e)] = e;
        int fresh = data.Count(r => r.Count > 0 && !byKey.ContainsKey(r[0]));
        for (int i = 0; i < fresh; i++) body.InsertRow(1);
        // new key elements come back with an empty or default name: hand those out to the new rows
        var pool = new FilteredElementCollector(doc, sch.Id).ToList().Where(e => !byKey.ContainsValue(e)).ToList();
        foreach (var r in data) {
            if (r.Count == 0 || r[0] == "") continue;
            Element el; bool isNew = !byKey.TryGetValue(r[0], out el);
            if (isNew) {
                if (pool.Count == 0) throw new InvalidOperationException("no key element left for " + r[0]);
                el = pool[0]; pool.RemoveAt(0); var kn = el.get_Parameter(BuiltInParameter.REF_TABLE_ELEM_NAME); if (kn != null && !kn.IsReadOnly) kn.Set(r[0]); byKey[r[0]] = el; created++;
            } else updated++;
            for (int c = 0; c < cols.Count && c + 1 < r.Count; c++) {
                var p = el.LookupParameter(cols[c]);
                if (p == null) { log.Add("param " + cols[c] + " missing on key element"); continue; }
                if (p.IsReadOnly) { log.Add("param " + cols[c] + " readonly"); continue; }
                if (p.StorageType == StorageType.String) p.Set(r[c + 1]);
                else if (p.StorageType == StorageType.Integer && int.TryParse(r[c + 1], out int iv)) p.Set(iv);
                else if (p.StorageType == StorageType.Double && double.TryParse(r[c + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out double dv)) p.Set(dv);
                else log.Add("param " + cols[c] + ": cannot set from '" + r[c + 1] + "'");
            }
        }
        var names = new HashSet<string>(data.Where(r => r.Count > 0).Select(r => r[0]));
        foreach (var e in new FilteredElementCollector(doc, sch.Id)) { var n = KeyName(e); if (!names.Contains(n)) surplus.Add(n); }
        if (dry) t.RollBack(); else t.Commit();
    } catch (Exception ex) { t.RollBack(); return new { ok = false, error = ex.Message.Split('\n')[0], log }; }
}
return new { ok = true, dry, schedule = A("schedule"), rows = data.Count, created, updated, surplus, log };
