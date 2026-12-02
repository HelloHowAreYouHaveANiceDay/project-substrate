// openings_from_module.cs -- place doors and windows on a building's long walls from the MODEL-PLAN "Openings" sequence strings.
// One character per opening, read left to right as seen from outside; '|' is a party wall. The string is written out for the whole
// pair (mirror included), so "W W D W | W D W W" puts the door of unit 1 at its right end and the door of unit 2 at its left end:
// the door x-positions come out symmetric about the party wall. A string with no '|' is one unit; a string with fewer groups than
// units repeats its groups in order (a pair string on a fourplex is the pair twice). With mirror_single:true a single group is
// mirrored on every other unit instead.
//
//   bim revit exec --instance <id> --file kit/openings_from_module.cs --args-json '{"bid":"A1","front":"0,-1","module":{"front":"W W D W | W D W W","rear":"L L s d s L L"},"families":{"W":"EC-Window 4030","D":"EC-Door 3070"},"sill_ft":{"W":3.0,"D":0.0},"source":"<manifest id p13>","confidence":"drawn","conflicts":"C12","dry":true}'
//
// args: bid (building id, EC_BuildingId on its walls, required) | front ("nx,ny" outward normal of the front elevation, required;
//       the rear is the opposite side) | module {front, rear} (sequence strings; either may be missing) | families {char: "Family: Type"
//       or "Type"} | sill_ft {char: feet} (default 0) | source, confidence, conflicts (written to EC_Source, EC_Confidence,
//       EC_ConflictIds) | phase (default "Existing") | key_prefix (default "OP:", Comments = "<prefix><bid>:<side><n>") | dry (true = build, count, roll back)
//       min_wall_ft (default 8: walls shorter than this are not facade walls) | mirror_single (default false)
//       A character with no family (and "_") leaves its slot empty. A building that already has "<key_prefix><bid>:" openings is skipped (rerun-safe).
// Rules: facade walls are the walls of the building whose direction is perpendicular to the front normal and whose midpoint lies on the
//   front side (rear: other side) of the building centre. Party walls are the building's walls parallel to the normal that fall strictly inside
//   the facade extent; they split it into unit spans. Openings sit evenly inside each unit span (centres at (i+0.5)/n of the span).
// result: { ok, dry, bid, placed: { "<char>": n }, perSide: { front: n, rear: n }, units, noHost: [ ... ], skipped, fails }
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string D(string k, string d) => A(k) == "" ? d : A(k);
JsonElement J(string k) {   // nested args arrive as objects (not strings): serialize them back; a JSON string is parsed as is
    if (args == null || !args.ContainsKey(k) || args[k] == null) return default(JsonElement);
    try { return JsonDocument.Parse(args[k] is string js ? js : JsonSerializer.Serialize(args[k])).RootElement.Clone(); } catch { return default(JsonElement); }
}
string bid = A("bid");
if (bid == "") return new { ok = false, error = "args.bid is required" };
var fparts = A("front").Trim('[', ']', ' ').Split(',', StringSplitOptions.RemoveEmptyEntries);
if (fparts.Length != 2) return new { ok = false, error = "args.front must be the outward front normal as \"nx,ny\"" };
double nx = double.Parse(fparts[0], System.Globalization.CultureInfo.InvariantCulture), ny = double.Parse(fparts[1], System.Globalization.CultureInfo.InvariantCulture);
double nl = Math.Sqrt(nx * nx + ny * ny); if (nl < 1e-9) return new { ok = false, error = "front normal is zero" }; nx /= nl; ny /= nl;
bool dry = A("dry").ToLowerInvariant() == "true";
bool mirrorSingle = A("mirror_single").ToLowerInvariant() == "true";
string keyPrefix = D("key_prefix", "OP:"), phaseName = D("phase", "Existing");
double minWall = double.Parse(D("min_wall_ft", "8"), System.Globalization.CultureInfo.InvariantCulture);
var module = J("module"); var families = J("families"); var sills = J("sill_ft");
if (module.ValueKind != JsonValueKind.Object) return new { ok = false, error = "args.module {front, rear} is required" };
string Str(JsonElement o, string k) => o.ValueKind == JsonValueKind.Object && o.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
double Sill(char c) => sills.ValueKind == JsonValueKind.Object && sills.TryGetProperty(c.ToString(), out var v) && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : 0.0;

Phase phase = new FilteredElementCollector(doc).OfClass(typeof(Phase)).Cast<Phase>().FirstOrDefault(x => x.Name == phaseName);
if (phase == null) return new { ok = false, error = "phase not found: " + phaseName };

// symbols by "Family: Type" or by type name
FamilySymbol Symbol(string spec) {
    foreach (var s in new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>()) {
        if (s.Name == spec || (s.FamilyName + ": " + s.Name) == spec) return s;
    }
    return null;
}
void SetS(Element e, string n, string v) { var p = e.LookupParameter(n); if (p != null && !p.IsReadOnly && p.StorageType == StorageType.String && v != "") p.Set(v); }

// the building's walls
var walls = new FilteredElementCollector(doc).OfClass(typeof(Wall)).Cast<Wall>()
    .Where(w => { var p = w.LookupParameter("EC_BuildingId"); return p != null && p.AsString() == bid && w.Location is LocationCurve lc && lc.Curve is Line; }).ToList();
if (walls.Count == 0) return new { ok = false, error = "no walls with EC_BuildingId=" + bid };
bool exists = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
    .Concat(new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Windows).WhereElementIsNotElementType())
    .Any(e => { var c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS); return c != null && (c.AsString() ?? "").StartsWith(keyPrefix + bid + ":"); });
if (exists) return new { ok = true, dry, bid, skipped = "already has " + keyPrefix + bid + ": openings" };

double cx = 0, cy = 0; foreach (var w in walls) { var l = (Line)((LocationCurve)w.Location).Curve; cx += (l.GetEndPoint(0).X + l.GetEndPoint(1).X) / 2; cy += (l.GetEndPoint(0).Y + l.GetEndPoint(1).Y) / 2; }
cx /= walls.Count; cy /= walls.Count;

var placed = new Dictionary<string, int>(); var perSide = new Dictionary<string, int>(); var noHost = new List<string>(); var fails = new List<string>();
int unitsFront = 0; int nPlaced = 0;
using (var tx = new Transaction(doc, "openings_from_module")) {
tx.Start();
try {
    foreach (var side in new[] { "front", "rear" }) {
        string seq = Str(module, side);
        if (seq.Trim() == "") continue;
        double sg = side == "front" ? 1 : -1;
        // facing the wall from outside, the viewer's right is (-ny, nx) for the front and the opposite for the rear
        double ax = -ny * sg, ay = nx * sg;
        var facade = new List<(Wall w, Line l, double s0, double s1)>();
        var party = new List<double>();
        foreach (var w in walls) {
            var l = (Line)((LocationCurve)w.Location).Curve;
            var p0 = l.GetEndPoint(0); var p1 = l.GetEndPoint(1);
            double dx = p1.X - p0.X, dy = p1.Y - p0.Y, len = Math.Sqrt(dx * dx + dy * dy); if (len < 1e-6) continue;
            double along = Math.Abs((dx * ax + dy * ay) / len);   // 1 = parallel to the facade
            double mx = (p0.X + p1.X) / 2 - cx, my = (p0.Y + p1.Y) / 2 - cy;
            double s0 = p0.X * ax + p0.Y * ay, s1 = p1.X * ax + p1.Y * ay;
            if (along > 0.9 && len >= minWall && (mx * nx + my * ny) * sg > 0) facade.Add((w, l, Math.Min(s0, s1), Math.Max(s0, s1)));
            else if (along < 0.1) party.Add((s0 + s1) / 2);
        }
        if (facade.Count == 0) { noHost.Add(side + ": no facade wall on that side"); continue; }
        double smin = facade.Min(f => f.s0), smax = facade.Max(f => f.s1);
        var cuts = party.Where(s => s > smin + 0.5 && s < smax - 0.5).OrderBy(s => s).ToList();
        var spans = new List<(double a, double b)>(); double prev = smin;
        foreach (var c in cuts) { if (c - prev > 0.5) spans.Add((prev, c)); prev = c; }
        spans.Add((prev, smax));
        var groups = seq.Split('|').Select(g => g.Split(' ', StringSplitOptions.RemoveEmptyEntries).SelectMany(t => t.ToCharArray()).ToList()).ToList();
        if (side == "front") unitsFront = spans.Count;
        for (int u = 0; u < spans.Count; u++) {
            List<char> g;
            if (groups.Count == 1 && mirrorSingle && u % 2 == 1) { g = new List<char>(groups[0]); g.Reverse(); }
            else g = groups[u % groups.Count];
            if (g.Count == 0) continue;
            double w0 = spans[u].a, w1 = spans[u].b;
            for (int i = 0; i < g.Count; i++) {
                char ch = g[i]; if (ch == '_') continue;
                double s = w0 + (i + 0.5) * (w1 - w0) / g.Count;
                string spec = families.ValueKind == JsonValueKind.Object && families.TryGetProperty(ch.ToString(), out var fv) ? fv.GetString() : "";
                string tag = side + " u" + (u + 1) + " #" + (i + 1) + " '" + ch + "'";
                if (spec == "") { noHost.Add(tag + ": no family for '" + ch + "'"); continue; }
                var sym = Symbol(spec);
                if (sym == null) { noHost.Add(tag + ": family not loaded: " + spec); continue; }
                var host = facade.FirstOrDefault(f => s >= f.s0 && s <= f.s1);
                if (host.w == null) { noHost.Add(tag + ": no wall at s=" + Math.Round(s, 2)); continue; }
                var q0 = host.l.GetEndPoint(0); var q1 = host.l.GetEndPoint(1);
                double t0 = q0.X * ax + q0.Y * ay, t1 = q1.X * ax + q1.Y * ay;
                double f01 = Math.Abs(t1 - t0) < 1e-9 ? 0.5 : (s - t0) / (t1 - t0);
                var pt = new XYZ(q0.X + (q1.X - q0.X) * f01, q0.Y + (q1.Y - q0.Y) * f01, q0.Z);
                if (!sym.IsActive) { sym.Activate(); doc.Regenerate(); }
                var lvl = (Level)doc.GetElement(host.w.LevelId);
                var fi = doc.Create.NewFamilyInstance(pt, sym, host.w, lvl, Autodesk.Revit.DB.Structure.StructuralType.NonStructural);
                var sp = fi.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM); double sillFt = Sill(ch);
                if (sp != null && !sp.IsReadOnly) sp.Set(sillFt);
                SetS(fi, "EC_BuildingId", bid); SetS(fi, "EC_Source", A("source")); SetS(fi, "EC_Confidence", A("confidence")); SetS(fi, "EC_ConflictIds", A("conflicts"));
                var cm = fi.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS); if (cm != null && !cm.IsReadOnly) cm.Set(keyPrefix + bid + ":" + side + nPlaced);
                var pc = fi.get_Parameter(BuiltInParameter.PHASE_CREATED); if (pc != null && !pc.IsReadOnly) pc.Set(phase.Id);
                nPlaced++;
                placed[ch.ToString()] = (placed.ContainsKey(ch.ToString()) ? placed[ch.ToString()] : 0) + 1;
                perSide[side] = (perSide.ContainsKey(side) ? perSide[side] : 0) + 1;
            }
        }
    }
    doc.Regenerate();
} catch (Exception ex) { fails.Add(ex.Message.Split('\n')[0]); }
// read everything the report needs BEFORE commit/rollback; a dry run or a failure rolls back and returns before any commit
if (dry) { tx.RollBack(); return new { ok = fails.Count == 0, dry, bid, placed, perSide, units = unitsFront, noHost, fails }; }
if (fails.Count > 0) { tx.RollBack(); return new { ok = false, dry, bid, placed, perSide, units = unitsFront, noHost, fails }; }
tx.Commit();
}
return new { ok = noHost.Count == 0, dry, bid, placed, perSide, units = unitsFront, noHost, fails };
