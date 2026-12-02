// shell_from_footprint.cs -- build one building shell per row from a footprint: level, floor, walls (gable ends and party walls
// follow the roof underside), roof, and unit rooms in phase Existing. One SubTransaction per building: a failure rolls that
// building back and the rest go on. Rows come from kit/prep_buildings.py (rect or polygon), in model feet.
//
//   bim revit exec --instance <id> --file kit/shell_from_footprint.cs --args-json '{"input":"<rows.json>","ids":"A1,A2","dry":false}'
//
// args: input (rows json, required) | ids (comma list, empty = all) | dry (true = build then roll back, report only)
//       wall_type, floor_type, roof_type (defaults "EC-Ext 6in generic", "EC-Floor slab 4in", "EC-Roof gable"); the hip roof
//       type is hip_roof_type (default "EC-Roof hip", duplicated from roof_type when absent) | level_prefix (default "FF ")
//       key_prefix (default "SH:", goes in Comments as "<key_prefix><id>:<category><n>") | phase (default "Existing")
//       long_edge (polygon hip roofs, default 45 ft: only edges at least this long slope) | floor_depth (default 0.3333 ft)
// row: id, ground, ff, eave, ridge, slope, roof_kind gable|hip|flat, units, roof (outline), walls (centreline loop),
//      party ([[p0,p1],...] one segment per party wall), room_pts ([[x,y],...] one room per point), shape rect|polygon,
//      props {name: string|number} written on every element the shell makes.
// Rules: a rect row with 4 corners gets gable end walls (edges 0 and 2) and, for gable roofs, slope on the long edges (1 and 3);
//   a hip roof slopes every edge. A polygon row with more than 4 vertices gets full-height walls and "long mode" slope
//   (only edges >= long_edge; all edges when none is) and a conflict line in the result: Revit's roof solver rejects some
//   non-convex outlines, so check the log. A building whose level "<level_prefix><id>" exists is skipped (rerun-safe).
// Rooms: made with NewRoom(phase) and placed with NewRoom(room, circuit) from get_PlanTopology(level, phase), so they land in the
//   target phase without touching ROOM_PHASE (read-only). A room that ends in another phase fails that building (rolled back).
// dry:true builds, reads areas and counts, then rolls the building back: made is 0 and the element count is unchanged.
//   The script opens one outer Transaction itself (exec skips its automatic one for such a script) and one SubTransaction per building.
// The roof is lifted until its top equals ground + ridge (the ridge error is reported); roof thickness is read from the type.
using System.IO;
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string D(string k, string d) => A(k) == "" ? d : A(k);
if (A("input") == "") return new { ok = false, error = "args.input is required: the rows json from prep_buildings.py" };
var rows = JsonDocument.Parse(File.ReadAllText(A("input"))).RootElement;
var want = new HashSet<string>(A("ids").Split(',', StringSplitOptions.RemoveEmptyEntries));
bool dry = A("dry").ToLowerInvariant() == "true";
string lvlPrefix = D("level_prefix", "FF "), keyPrefix = D("key_prefix", "SH:"), phaseName = D("phase", "Existing");
double longEdge = double.Parse(D("long_edge", "45"), System.Globalization.CultureInfo.InvariantCulture);
double floorDepth = double.Parse(D("floor_depth", "0.3333"), System.Globalization.CultureInfo.InvariantCulture);

T Find<T>(string name) where T : Element => new FilteredElementCollector(doc).OfClass(typeof(T)).Cast<T>().FirstOrDefault(x => x.Name == name);
var phase = Find<Phase>(phaseName);
if (phase == null) return new { ok = false, error = "phase not found: " + phaseName };
var wt = Find<WallType>(D("wall_type", "EC-Ext 6in generic"));
var ft = Find<FloorType>(D("floor_type", "EC-Floor slab 4in"));
var rtGable = Find<RoofType>(D("roof_type", "EC-Roof gable"));
if (wt == null || ft == null || rtGable == null) return new { ok = false, error = "type not found (wall_type / floor_type / roof_type): " + (wt == null ? "wall " : "") + (ft == null ? "floor " : "") + (rtGable == null ? "roof" : "") };
var levels = new HashSet<string>(new FilteredElementCollector(doc).OfClass(typeof(Level)).Cast<Level>().Select(l => l.Name));

RoofType HipType() {
    string n = D("hip_roof_type", "EC-Roof hip");
    var h = Find<RoofType>(n);
    if (h != null) return h;
    h = (RoofType)rtGable.Duplicate(n);   // runs inside the building's SubTransaction, so it rolls back with it
    return h;
}
void SetS(Element e, string n, string v) { var p = e.LookupParameter(n); if (p != null && !p.IsReadOnly && p.StorageType == StorageType.String && v != null) p.Set(v); }
void SetProps(Element e, JsonElement props) {
    foreach (var kv in props.EnumerateObject()) {
        var p = e.LookupParameter(kv.Name); if (p == null || p.IsReadOnly) continue;
        switch (p.StorageType) {
            case StorageType.String: p.Set(kv.Value.ValueKind == JsonValueKind.String ? kv.Value.GetString() : kv.Value.ToString()); break;
            case StorageType.Integer: if (kv.Value.ValueKind == JsonValueKind.True || kv.Value.ValueKind == JsonValueKind.False) p.Set(kv.Value.GetBoolean() ? 1 : 0); else if (kv.Value.ValueKind == JsonValueKind.Number) p.Set(kv.Value.GetInt32()); break;
            case StorageType.Double: if (kv.Value.ValueKind == JsonValueKind.Number) p.Set(kv.Value.GetDouble()); break;
        }
    }
}
XYZ P(JsonElement a, double z) => new XYZ(a[0].GetDouble(), a[1].GetDouble(), z);
List<XYZ> Pts(JsonElement arr, double z) => arr.EnumerateArray().Select(a => P(a, z)).ToList();
double Len(XYZ a, XYZ b) => Math.Sqrt((a.X - b.X) * (a.X - b.X) + (a.Y - b.Y) * (a.Y - b.Y));

var res = new List<object>(); var fails = new List<string>(); var conflicts = new List<string>(); var skipped = new List<string>(); int made = 0;
// exec skips its automatic transaction for a script that opens one itself, and a SubTransaction needs an open Transaction:
// one outer Transaction here, one SubTransaction per building inside it (a dry run rolls the outer one back too)
using (var tx = new Transaction(doc, "shell_from_footprint")) {
tx.Start();
foreach (var b in rows.EnumerateArray()) {
    string id = b.GetProperty("id").GetString();
    if (want.Count > 0 && !want.Contains(id)) continue;
    if (levels.Contains(lvlPrefix + id)) { skipped.Add(id + " already has level " + lvlPrefix + id); continue; }
    double g = b.GetProperty("ground").GetDouble(), ff = b.GetProperty("ff").GetDouble(), eave = b.GetProperty("eave").GetDouble(), ridge = b.GetProperty("ridge").GetDouble();
    double slope = b.GetProperty("slope").GetDouble(); double inset = b.TryGetProperty("inset", out var ins) ? ins.GetDouble() : 1.75;
    string kind = b.GetProperty("roof_kind").GetString(); int units = b.GetProperty("units").GetInt32();
    var created = new List<Element>(); var rooms = new List<Autodesk.Revit.DB.Architecture.Room>(); var local = new List<string>();
    using (var sp = new SubTransaction(doc)) {
        sp.Start();
        try {
            var lvl = Level.Create(doc, ff); lvl.Name = lvlPrefix + id;
            var w = Pts(b.GetProperty("walls"), ff);
            var rp = Pts(b.GetProperty("roof"), ff);
            bool rect = w.Count == 4 && rp.Count == 4;
            var rt = kind == "hip" ? HipType() : rtGable;
            // which roof edges define slope (same order as the footprint curves). A polygon whose edges are all shorter than
            // long_edge slopes every edge; a building that still has no sloped edge is a flat roof at the eave (never lifted)
            var slopeEdge = new bool[rp.Count];
            for (int i = 0; i < rp.Count; i++) {
                double el = Len(rp[i], rp[(i + 1) % rp.Count]);
                slopeEdge[i] = kind == "flat" ? false : kind == "hip" ? (rect || el >= longEdge) : (rect ? (i == 1 || i == 3) : el >= longEdge);
            }
            if (!rect && kind != "flat" && !slopeEdge.Contains(true)) { for (int i = 0; i < slopeEdge.Length; i++) slopeEdge[i] = true; local.Add(id + ": no roof edge >= " + longEdge + " ft: every edge slopes"); }
            bool anySlope = slopeEdge.Contains(true) && slope > 0;
            if (!anySlope) kind = "flat";
            double thick = 0.5; var cs = rt.GetCompoundStructure(); if (cs != null) thick = cs.GetWidth();
            double topAbs = kind == "flat" ? g + eave - thick - 0.02 : g + eave + slope * inset - thick - 0.02;   // roof underside at the wall line
            double topH = topAbs - ff;
            var loop = new CurveLoop(); for (int i = 0; i < w.Count; i++) loop.Append(Line.CreateBound(w[i], w[(i + 1) % w.Count]));
            var fl = Floor.Create(doc, new List<CurveLoop> { loop }, ft.Id, lvl.Id); created.Add(fl);
            var flo = fl.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM); if (flo != null && !flo.IsReadOnly) flo.Set(floorDepth);
            double apexAbs = g + ridge - thick - 0.02;
            Wall Profiled(XYZ p0, XYZ p1) {   // gable end / party wall: top follows the roof underside, apex over the ridge
                var m = (p0 + p1) / 2; var pr = new List<Curve>();
                var q = new List<XYZ> { p0, p1, new XYZ(p1.X, p1.Y, topAbs), new XYZ(m.X, m.Y, apexAbs), new XYZ(p0.X, p0.Y, topAbs) };
                for (int i = 0; i < 5; i++) pr.Add(Line.CreateBound(q[i], q[(i + 1) % 5]));
                return Wall.Create(doc, pr, wt.Id, lvl.Id, false);
            }
            bool peaked = rect && kind != "flat";
            for (int i = 0; i < w.Count; i++) {
                bool end = rect && (i == 0 || i == 2);
                if (end && peaked) created.Add(Profiled(w[i], w[(i + 1) % w.Count]));
                else created.Add(Wall.Create(doc, Line.CreateBound(w[i], w[(i + 1) % w.Count]), wt.Id, lvl.Id, topH, 0, false, false));
            }
            if (b.TryGetProperty("party", out var party))
                foreach (var seg in party.EnumerateArray()) {
                    var a0 = P(seg[0], ff); var a1 = P(seg[1], ff);
                    if (peaked) created.Add(Profiled(a0, a1)); else created.Add(Wall.Create(doc, Line.CreateBound(a0, a1), wt.Id, lvl.Id, topH, 0, false, false));
                }
            var fp = new CurveArray(); for (int i = 0; i < rp.Count; i++) fp.Append(Line.CreateBound(rp[i], rp[(i + 1) % rp.Count]));
            var mca = new ModelCurveArray();
            var roof = doc.Create.NewFootPrintRoof(fp, lvl, rt, out mca);
            for (int i = 0; i < mca.Size; i++) {
                var mc = mca.get_Item(i);
                var cv = (Line)mc.GeometryCurve;
                bool slopes = i < slopeEdge.Length && slopeEdge[i];
                roof.set_DefinesSlope(mc, slopes); if (slopes) roof.set_SlopeAngle(mc, slope);
            }
            if (kind == "hip" && !rect) local.Add(id + ": hip roof on a " + rp.Count + "-vertex outline uses long mode (edges >= " + longEdge + " ft slope); inspect the roof");
            var rbo = roof.get_Parameter(BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM); rbo.Set(g + eave - ff);
            created.Add(roof);
            doc.Regenerate();
            double ridgeErr = 0;
            if (kind != "flat") {
                var bb = roof.get_BoundingBox(null); double dz = (g + ridge) - bb.Max.Z; rbo.Set(g + eave - ff + dz); doc.Regenerate();
                bb = roof.get_BoundingBox(null); ridgeErr = bb.Max.Z - (g + ridge);
            }
            // walls and roof must be in the target phase BEFORE the plan topology is read: circuits only see elements of that phase
            foreach (var e in created) { var pc0 = e.get_Parameter(BuiltInParameter.PHASE_CREATED); if (pc0 != null && !pc0.IsReadOnly) pc0.Set(phase.Id); }
            doc.Regenerate();
            // NewRoom(room, circuit) needs a plan view of the level in the target phase ("Cannot find view for the room" otherwise)
            var pv = new FilteredElementCollector(doc).OfClass(typeof(ViewPlan)).Cast<ViewPlan>()
                .FirstOrDefault(v => !v.IsTemplate && v.ViewType == ViewType.FloorPlan && v.GenLevel != null && v.GenLevel.Id == lvl.Id);
            if (pv == null) {
                var vft = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(x => x.ViewFamily == ViewFamily.FloorPlan);
                pv = ViewPlan.Create(doc, vft.Id, lvl.Id);
            }
            var vph = pv.get_Parameter(BuiltInParameter.VIEW_PHASE); if (vph != null && !vph.IsReadOnly) vph.Set(phase.Id);
            doc.Regenerate();
            var rpts = b.GetProperty("room_pts").EnumerateArray().ToList();
            var topo = doc.get_PlanTopology(lvl, phase);   // circuits of the walls just made, as seen in the target phase
            for (int k = 0; k < rpts.Count; k++) {
                double ru = rpts[k][0].GetDouble(), rv = rpts[k][1].GetDouble();
                // PlanTopology has no point lookup: try the free circuits nearest (by their inside point) to the room point first and keep
                // the room only when it contains the point (a wrong guess is deleted and the next circuit tried)
                var cands = topo.Circuits.Cast<PlanCircuit>().Where(c => !c.IsRoomLocated)
                    .OrderBy(c => { var q = c.GetPointInside(); return (q.U - ru) * (q.U - ru) + (q.V - rv) * (q.V - rv); }).ToList();
                if (cands.Count == 0) throw new InvalidOperationException("room not enclosed " + k);
                Autodesk.Revit.DB.Architecture.Room rm = null;
                string dbg = "";
                foreach (var circ in cands) {
                    var t = doc.Create.NewRoom(phase);   // unplaced room made in the target phase, then placed in the circuit
                    t = doc.Create.NewRoom(t, circ);
                    doc.Regenerate();
                    if (t != null) dbg += " [area " + Math.Round(t.Area, 1) + " loc " + ((t.Location as LocationPoint) != null ? ((t.Location as LocationPoint).Point.X + "," + (t.Location as LocationPoint).Point.Y) : "?") + "]";
                    if (t != null && t.IsPointInRoom(new XYZ(ru, rv, lvl.Elevation + 1.0))) { rm = t; break; }
                    if (t != null) doc.Delete(t.Id);
                }
                if (rm == null) throw new InvalidOperationException("room not placed " + k + " pt " + ru + "," + rv + " cands " + cands.Count + dbg);
                var rph = rm.get_Parameter(BuiltInParameter.ROOM_PHASE);
                if (rph == null || rph.AsElementId() != phase.Id) throw new InvalidOperationException("room " + k + " is in phase " + (rph == null ? "?" : rph.AsValueString()) + ", not " + phaseName);
                string un = id + "-" + (char)('A' + k);
                rm.Name = "UNIT"; rm.Number = un; SetS(rm, "EC_UnitNumber", un); rooms.Add(rm); created.Add(rm);
            }
            int ck = 0;
            foreach (var e in created) {
                SetS(e, "EC_BuildingId", id);
                if (b.TryGetProperty("props", out var props)) SetProps(e, props);
                var cm = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS); if (cm != null && !cm.IsReadOnly) cm.Set(keyPrefix + id + ":" + e.Category.Name + (ck++));
                var pc = e.get_Parameter(BuiltInParameter.PHASE_CREATED); if (pc != null && !pc.IsReadOnly) pc.Set(phase.Id);
            }
            // read everything the report needs BEFORE commit/rollback: after a rollback the elements no longer exist
            var areas = rooms.Select(r => Math.Round(r.Area, 0)).ToList(); int nCreated = created.Count, nRooms = rooms.Count;
            if (dry) sp.RollBack(); else { sp.Commit(); made++; }
            conflicts.AddRange(local);
            res.Add(new { id, ridgeErr = Math.Round(ridgeErr, 3), n = nCreated, rooms = nRooms, area = areas });
        } catch (Exception ex) { if (sp.GetStatus() == TransactionStatus.Started) sp.RollBack(); fails.Add(id + ": " + ex.Message.Split('\n')[0]); }
    }
}
if (dry) tx.RollBack(); else tx.Commit();
}
return new { ok = fails.Count == 0, dry, made, fails, conflicts, skipped, res };
