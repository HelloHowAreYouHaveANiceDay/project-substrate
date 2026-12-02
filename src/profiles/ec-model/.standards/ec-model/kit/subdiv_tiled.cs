// subdiv_tiled.cs -- create toposolid sub-divisions from a JSON file, in tiles, one transaction per tile.
//
//   bim revit exec --instance <id> --no-transaction --file kit/subdiv_tiled.cs --args-json \
//     '{"input":"<subdivisions.json>","host_type":"<toposolid type name of the host>","phase":"<phase name>","tile_max_vertices":200,"from":0,"to":9999,"save_every_tiles":0}'
//
// input: {"subdivisions":[{"outer":[[x,y],...],"holes":[[[x,y],...]],"type":"<ToposolidType name>","source":"<manifest id + page>","conf":"measured|drawn|inferred|assumed"}]}
// Coordinates are feet in the model's internal origin. Run with --no-transaction: this script opens its own transaction per tile.
//
// Never delete SketchPlanes in bulk to clean up: toposolid sketch planes are owned by the toposolid, and deleting them deletes the
// host and its subdivisions. Check with kit/qa_counts.cs (--expect the previous counts) after every step that removes elements.
//
// Why tiles: a Revit sub-division whose loop is too heavy hangs the API call, and one rollback then costs the whole batch.
// Subdivisions are packed in order into tiles of at most tile_max_vertices vertices (default 200, outer + holes); each tile is
// one Transaction, committed or rolled back on its own. A single subdivision above the cap is NOT split (its geometry would
// change): it is reported as oversize and skipped. Already-created ones are skipped by the EC_Notes tag "sd<index>", so a
// rerun after a timeout resumes. save_every_tiles > 0 saves the document after every N committed tiles (the save hook), so a
// crash loses at most N tiles. Reply: ok/fail/oversize counts and one log line per subdivision.
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
int AI(string k, int d) => int.TryParse(A(k), out var v) ? v : d;
if (A("input") == "") return new { ok = false, error = "args.input is required: the subdivisions json" };
int cap = AI("tile_max_vertices", 200), from = AI("from", 0), to = AI("to", int.MaxValue), saveEvery = AI("save_every_tiles", 0);
var input = JsonDocument.Parse(File.ReadAllText(A("input"))).RootElement;
var subs = input.GetProperty("subdivisions").EnumerateArray().ToList();

var hosts = new FilteredElementCollector(doc).OfClass(typeof(Toposolid)).Cast<Toposolid>()
    .Where(t => t.HostTopoId == ElementId.InvalidElementId && (A("host_type") == "" || doc.GetElement(t.GetTypeId()).Name == A("host_type"))).ToList();
if (hosts.Count == 0) return new { ok = false, error = "no host toposolid" + (A("host_type") == "" ? "" : " of type " + A("host_type")) };
var host = hosts[0];
var types = new FilteredElementCollector(doc).OfClass(typeof(ToposolidType)).Cast<ToposolidType>().ToDictionary(t => t.Name, t => t.Id);
Element phase = A("phase") == "" ? null : new FilteredElementCollector(doc).OfClass(typeof(Phase)).FirstOrDefault(p => p.Name == A("phase"));
void SetP(Element e, string n, string v) { var p = e.LookupParameter(n); if (p != null && !p.IsReadOnly && p.StorageType == StorageType.String) p.Set(v); }
CurveLoop Loop(JsonElement ring) {
    var pts = new List<XYZ>();
    foreach (var v in ring.EnumerateArray()) { var q = new XYZ(v[0].GetDouble(), v[1].GetDouble(), 0); if (pts.Count == 0 || pts[pts.Count - 1].DistanceTo(q) > 0.05) pts.Add(q); }
    while (pts.Count > 1 && pts[0].DistanceTo(pts[pts.Count - 1]) <= 0.05) pts.RemoveAt(pts.Count - 1);
    var l = new CurveLoop();
    for (int i = 0; i < pts.Count; i++) l.Append(Line.CreateBound(pts[i], pts[(i + 1) % pts.Count]));
    return l;
}
int Verts(JsonElement s) => s.GetProperty("outer").GetArrayLength() + s.GetProperty("holes").EnumerateArray().Sum(h => h.GetArrayLength());

var done = new HashSet<string>(new FilteredElementCollector(doc).OfClass(typeof(Toposolid)).Cast<Toposolid>()
    .Select(t => t.LookupParameter("EC_Notes")?.AsString() ?? "").Where(s => s.StartsWith("sd")));
var log = new List<string>(); int ok = 0, fail = 0, oversize = 0, tilesCommitted = 0;

// pack into tiles: indexes in range, not done, in order, each tile <= cap vertices
var tiles = new List<List<int>>(); var cur = new List<int>(); int curV = 0;
for (int idx = 0; idx < subs.Count; idx++) {
    if (idx < from || idx > to || done.Contains("sd" + idx)) continue;
    int v = Verts(subs[idx]);
    if (v > cap) { oversize++; fail++; log.Add("#" + idx + " failed: oversize " + v + " > " + cap + " vertices, run kit/prep_polygons.py first"); continue; }
    if (curV + v > cap && cur.Count > 0) { tiles.Add(cur); cur = new List<int>(); curV = 0; }
    cur.Add(idx); curV += v;
}
if (cur.Count > 0) tiles.Add(cur);

int ti = 0;
foreach (var tile in tiles) {
    ti++;
    var sw = System.Diagnostics.Stopwatch.StartNew();
    int made = 0;
    using (var tx = new Transaction(doc, "subdivision tile " + ti))
    {
        tx.Start();
        try {
            foreach (var idx in tile) {
                var s = subs[idx];
                var loops = new List<CurveLoop> { Loop(s.GetProperty("outer")) };
                foreach (var h in s.GetProperty("holes").EnumerateArray()) loops.Add(Loop(h));
                var sub = host.CreateSubDivision(doc, loops);
                var tn = s.GetProperty("type").GetString();
                if (!types.ContainsKey(tn)) throw new InvalidOperationException("no toposolid type '" + tn + "'");
                sub.ChangeTypeId(types[tn]);
                if (phase != null) sub.get_Parameter(BuiltInParameter.PHASE_CREATED).Set(phase.Id);
                SetP(sub, "EC_Source", s.GetProperty("source").GetString());
                SetP(sub, "EC_Confidence", s.GetProperty("conf").GetString());
                SetP(sub, "EC_Notes", "sd" + idx);
                made++;
            }
            tx.Commit(); ok += made; tilesCommitted++;
            log.Add("tile " + ti + " ok " + made + " subdivisions " + sw.Elapsed.TotalSeconds.ToString("F1") + "s (#" + tile.First() + "-#" + tile.Last() + ")");
        } catch (Exception ex) {
            tx.RollBack(); fail += tile.Count;
            log.Add("tile " + ti + " FAIL (rolled back, " + tile.Count + " subdivisions #" + tile.First() + "-#" + tile.Last() + "): " + ex.Message.Split('\n')[0]);
        }
    }
    if (saveEvery > 0 && tilesCommitted > 0 && tilesCommitted % saveEvery == 0) {
        try { doc.Save(); log.Add("saved after tile " + ti); } catch (Exception ex) { log.Add("save failed: " + ex.Message.Split('\n')[0]); }
    }
}
return new { ok = fail == 0, created = ok, failed = fail, oversize, tiles = tiles.Count, log };
