// copy_proto.cs -- copy a prototype's elements to target units by translation, view to view, so the copies re-host to
// each target's own levels. Generalised from a one-off per-site copy helper: nothing about a site is fixed here.
//
//   bim revit exec --instance <id> --file kit/copy_proto.cs --args-json '{"input":"<copies.json>","dry":false}'
//
// input: {"key_prefix":"S6:","source_view":"<view that shows the prototype>","level_name":"<target level name, {target} is replaced>",
//         "view_name":"<name for the scratch plan, {target}>","copies":[{"target":"<id>","proto":"<id>","dx":ft,"dy":ft,"set":{"EC_BuildingId":"<id>"}}]}
// Prototype elements are the ones whose Comments start with "<key_prefix><proto>:". Each copy's Comments are rewritten to
// "<key_prefix><target>:<rest>" so a rerun finds them; "set" writes string parameters on every keyed element. "dry":true rolls each copy back.
// Translation only (no rotation): use it only for identical units on a grid. For buildings that differ in size, pitch or
// azimuth, build each shell from its footprint with kit/shell_from_footprint.cs. One transaction per copy; a failed copy is rolled back and reported, the rest go on.
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
if (!args.ContainsKey("input") || A("input") == "") return new { ok = false, error = "args.input is required: the copies json" };
bool dry = A("dry").ToLowerInvariant() == "true";
var inp = JsonDocument.Parse(File.ReadAllText(A("input"))).RootElement;
string keyPrefix = inp.GetProperty("key_prefix").GetString();
string levelPat = inp.GetProperty("level_name").GetString(), viewPat = inp.GetProperty("view_name").GetString();
string Cm(Element e) { var c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS); return c == null ? null : c.AsString(); }
View FindView(string n) => new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().FirstOrDefault(v => !v.IsTemplate && v.Name == n);
Level FindLevel(string n) => new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().FirstOrDefault(l => l.Name == n);
void SetP(Element e, string n, string v) { var p = e.LookupParameter(n); if (p != null && !p.IsReadOnly && p.StorageType == StorageType.String) p.Set(v); }
var srcView = FindView(inp.GetProperty("source_view").GetString());
if (srcView == null) return new { ok = false, error = "source_view not found" };
var log = new List<string>(); int okN = 0, failN = 0;
foreach (var cp in inp.GetProperty("copies").EnumerateArray()) {
    string target = cp.GetProperty("target").GetString(), proto = cp.GetProperty("proto").GetString();
    if (target == proto) { log.Add(target + " is the prototype: skipped"); continue; }
    string prefix = keyPrefix + proto + ":";
    var all = new FilteredElementCollector(doc).WhereElementIsNotElementType().Where(e => { var c = Cm(e); return c != null && c.StartsWith(prefix); }).ToList();
    var main = all.Where(e => !(e is FamilyInstance fi && fi.SuperComponent != null)).Select(e => e.Id).ToList();
    if (main.Count == 0) { log.Add(target + " <- " + proto + ": no prototype elements with Comments prefix " + prefix); failN++; continue; }
    var tr = Transform.CreateTranslation(new XYZ(cp.GetProperty("dx").GetDouble(), cp.GetProperty("dy").GetDouble(), 0));
    using (var t = new Transaction(doc, "copy " + proto + " -> " + target)) {
        t.Start();
        try {
            var lvl = FindLevel(levelPat.Replace("{target}", target));
            if (lvl == null) throw new InvalidOperationException("level not found: " + levelPat.Replace("{target}", target));
            var vft = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(v => v.ViewFamily == ViewFamily.FloorPlan);
            var dview = ViewPlan.Create(doc, vft.Id, lvl.Id); dview.Name = viewPat.Replace("{target}", target);
            doc.Regenerate();
            var created = ElementTransformUtils.CopyElements(srcView, main, dview, tr, new CopyPasteOptions());
            doc.Regenerate();
            int keyed = 0;
            foreach (var id in created) {
                var e = doc.GetElement(id); if (e == null) continue;
                var c = Cm(e);
                if (c != null && c.StartsWith(prefix)) { e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(keyPrefix + target + ":" + c.Substring(prefix.Length)); keyed++; }
                if (cp.TryGetProperty("set", out var set)) foreach (var kv in set.EnumerateObject()) SetP(e, kv.Name, kv.Value.GetString());
            }
            doc.Delete(dview.Id);
            if (dry) { t.RollBack(); log.Add(target + " <- " + proto + ": dry run, " + created.Count + " ids, rolled back"); }
            else { t.Commit(); okN++; log.Add(target + " <- " + proto + ": copied " + created.Count + " ids, " + keyed + " keyed"); }
        } catch (Exception ex) {
            t.RollBack(); failN++; log.Add(target + " <- " + proto + " FAIL (rolled back): " + ex.Message.Split('\n')[0]);
        }
    }
}
return new { ok = failN == 0, dry, copied = okN, failed = failN, log };
