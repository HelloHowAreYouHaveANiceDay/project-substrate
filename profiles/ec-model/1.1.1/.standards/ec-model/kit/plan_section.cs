// plan_section.cs -- a rotated building plan. No API rotates a plan view's crop, so this makes a looking-down SECTION whose
// right direction runs along the building's long axis, with a verified orientation (Revit flips the section's Z basis
// unpredictably: four sign combinations are tried after Regenerate and the first one that checks out is kept).
//
//   bim revit exec --instance <id> --file kit/plan_section.cs --args-json '{"bid":"A1","azimuth":45,"cut":4,"depth":12,"margin":10}'
//
// args: bid (EC_BuildingId, required) | azimuth (degrees CCW from +X of the building's long axis, default 0)
//       cut (ft above the building's lowest element, default 4) | depth (ft looked at below the cut, default 12)
//       margin (ft of clear space around the building, default 10) | scale (default 96 = 1/8 in)
//       name (view name, default "<bid> plan") | labels (default true: one TextNote per unit room, plus a north arrow)
//       origin ([x,y] override of the centre, default the building's extent centre) | half ([hx,hy] override of the half sizes)
//       redo (true deletes a view of the same name first)
// What it does: finds every wall/floor/roof/door/window/room with EC_BuildingId = bid, centres the crop on them in the
//   building's own frame, hides every element that carries a different EC_BuildingId (HideElements), hides model curves and
//   viewer marks, and writes a TextNote per room (rooms do not draw in sections). The view uses HLR at Fine detail.
// Reply: {ok, view, id, orientation: [tried...], right_u, up_w, view_dir_z, hidden, labels}. ok is false when no
//   combination matched or the building has no elements. The check: right_u > 0.9 (right = long axis), up_w > 0.9
//   (up = the perpendicular), view_dir_z > 0.5 (looking down), crop z range = [cut - depth, cut].
using System.Text.Json;

if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
double D(string k, double d) => A(k) == "" ? d : double.Parse(A(k), System.Globalization.CultureInfo.InvariantCulture);
string bid = A("bid");
if (bid == "") return new { ok = false, error = "args.bid (EC_BuildingId) is required" };
double az = D("azimuth", 0) * Math.PI / 180.0, cutAbove = D("cut", 4), depth = D("depth", 12), margin = D("margin", 10);
int scale = (int)D("scale", 96);
string name = A("name") == "" ? bid + " plan" : A("name");
bool labels = A("labels") != "false" && A("labels") != "False";
var log = new List<string>();

var cats = new[] { BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Roofs, BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows, BuiltInCategory.OST_Rooms };
var mine = new List<Element>(); var others = new List<ElementId>();
foreach (var bc in cats)
    foreach (var e in new FilteredElementCollector(doc).OfCategory(bc).WhereElementIsNotElementType()) {
        var sv = e.LookupParameter("EC_BuildingId")?.AsString();
        if (string.IsNullOrEmpty(sv)) continue;
        if (sv == bid) mine.Add(e); else others.Add(e.Id);
    }
if (mine.Count == 0) return new { ok = false, error = "no elements with EC_BuildingId = " + bid };

XYZ U = new XYZ(Math.Cos(az), Math.Sin(az), 0), Wv = XYZ.BasisZ.CrossProduct(U).Normalize();
double u0 = 1e9, u1 = -1e9, w0 = 1e9, w1 = -1e9, zlo = 1e9;
foreach (var e in mine) {
    var bb = e.get_BoundingBox(null); if (bb == null) continue;
    zlo = Math.Min(zlo, bb.Min.Z);
    foreach (var x in new[] { bb.Min.X, bb.Max.X }) foreach (var y in new[] { bb.Min.Y, bb.Max.Y }) {
        double u = x * U.X + y * U.Y, w = x * Wv.X + y * Wv.Y;
        u0 = Math.Min(u0, u); u1 = Math.Max(u1, u); w0 = Math.Min(w0, w); w1 = Math.Max(w1, w);
    }
}
XYZ ctr = (U * ((u0 + u1) / 2)) + (Wv * ((w0 + w1) / 2));
double hx = (u1 - u0) / 2 + margin, hy = (w1 - w0) / 2 + margin;
if (args != null && args.ContainsKey("origin") && args["origin"] != null) { var o = JsonDocument.Parse(args["origin"].ToString()).RootElement; ctr = new XYZ(o[0].GetDouble(), o[1].GetDouble(), 0); }
if (args != null && args.ContainsKey("half") && args["half"] != null) { var h = JsonDocument.Parse(args["half"].ToString()).RootElement; hx = h[0].GetDouble(); hy = h[1].GetDouble(); }
double cutz = zlo + cutAbove;

var secT = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(v => v.ViewFamily == ViewFamily.Section);
var old = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().FirstOrDefault(v => !v.IsTemplate && v.Name == name);
if (old != null) { if (A("redo") == "true") doc.Delete(old.Id); else return new { ok = false, error = "view exists: " + name + " (pass redo:true)" }; }

ViewSection vs = null; string tried = "";
foreach (var (sx, sy) in new[] { (-1, 1), (1, 1), (1, -1), (-1, -1) }) {
    var tt = Transform.Identity; tt.Origin = new XYZ(ctr.X, ctr.Y, cutz - depth); tt.BasisX = U * sx; tt.BasisY = Wv * sy; tt.BasisZ = tt.BasisX.CrossProduct(tt.BasisY);
    var box = new BoundingBoxXYZ { Transform = tt, Min = new XYZ(-hx, -hy, -depth), Max = new XYZ(hx, hy, 0) };
    var cand = ViewSection.CreateSection(doc, secT.Id, box); doc.Regenerate();
    var cb = cand.CropBox;
    double z0 = cb.Transform.Origin.Z + cb.Transform.BasisZ.Z * cb.Min.Z, z1 = cb.Transform.Origin.Z + cb.Transform.BasisZ.Z * cb.Max.Z;
    bool ok = cand.ViewDirection.Z > 0.5 && cand.RightDirection.DotProduct(U) > 0.9 && cand.UpDirection.DotProduct(Wv) > 0.9
        && Math.Abs(Math.Min(z0, z1) - (cutz - depth)) < 0.1 && Math.Abs(Math.Max(z0, z1) - cutz) < 0.1;
    tried += "(" + sx + "," + sy + ")" + (ok ? "ok" : "no:" + cand.RightDirection.DotProduct(U).ToString("0.0") + "/" + cand.UpDirection.DotProduct(Wv).ToString("0.0") + "/" + cand.ViewDirection.Z.ToString("0")) + " ";
    if (ok) { vs = cand; break; } else doc.Delete(cand.Id);
}
if (vs == null) return new { ok = false, error = "no orientation worked", orientation = tried };

vs.Name = name; vs.Scale = scale; vs.DetailLevel = ViewDetailLevel.Fine; vs.DisplayStyle = DisplayStyle.HLR;
foreach (var c in new[] { BuiltInCategory.OST_Viewers, BuiltInCategory.OST_Cameras, BuiltInCategory.OST_Elev, BuiltInCategory.OST_Sections, BuiltInCategory.OST_Grids, BuiltInCategory.OST_Levels, BuiltInCategory.OST_Toposolid, BuiltInCategory.OST_Planting })
    { try { vs.SetCategoryHidden(new ElementId(c), true); } catch { } }
try { if (others.Count > 0) vs.HideElements(others); } catch (Exception ex) { log.Add("hide neighbours failed: " + ex.Message.Split('\n')[0]); }
try { var mc = new FilteredElementCollector(doc).OfClass(typeof(CurveElement)).Cast<CurveElement>().Where(e => !e.ViewSpecific).Select(e => e.Id).ToList(); if (mc.Count > 0) vs.HideElements(mc); } catch (Exception ex) { log.Add("hide curves failed: " + ex.Message.Split('\n')[0]); }

// unit labels and a north arrow, in view coordinates (rooms do not draw in sections)
int made = 0;
if (labels) {
    var tnt = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().ToList();
    ElementId TT(params string[] names) { foreach (var n in names) { var t = tnt.FirstOrDefault(x => x.Name == n); if (t != null) return t.Id; } return tnt.First().Id; }
    double pf = scale / 12.0;   // model ft per paper inch
    foreach (var r in mine.OfType<Autodesk.Revit.DB.Architecture.Room>()) {
        var lp = r.Location as LocationPoint; if (lp == null) continue;
        string txt = (r.Name.Contains(r.Number) ? r.Name : r.Number + " " + r.Name) + "\r" + Math.Round(r.Area).ToString("N0") + " sf";
        var o = new TextNoteOptions(TT("ec-unit", "ec-small", "ec-label")) { HorizontalAlignment = HorizontalTextAlignment.Center };
        TextNote.Create(doc, vs.Id, new XYZ(lp.Point.X, lp.Point.Y, cutz) + Wv * (0.16 * pf), txt, o); made++;
    }
    XYZ P(double a, double b) => new XYZ(ctr.X, ctr.Y, cutz) + U * a + Wv * b;
    XYZ nrth = XYZ.BasisY; double na = nrth.DotProduct(U), nb = nrth.DotProduct(Wv), len = 0.4 * pf;
    XYZ c1 = P(hx - 0.3 * pf - Math.Max(0, -na) * len, hy - 0.2 * pf), dirv = U * na + Wv * nb, c0 = c1 - dirv * len, pr = U * (-nb) + Wv * na;
    var gs = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines).SubCategories.Cast<Category>().FirstOrDefault(c => c.Name == "<Medium Lines>")?.GetGraphicsStyle(GraphicsStyleType.Projection);
    foreach (var (pa, pb) in new[] { (c0, c1), (c1, c1 - dirv * len * 0.3 + pr * len * 0.12), (c1, c1 - dirv * len * 0.3 - pr * len * 0.12) }) {
        var dc = doc.Create.NewDetailCurve(vs, Line.CreateBound(pa, pb)); if (gs != null) dc.LineStyle = gs;
    }
    TextNote.Create(doc, vs.Id, c1 + U * (0.06 * pf) + Wv * (0.06 * pf), "N", TT("ec-label", "ec-small"));
}
doc.Regenerate();
double ru = vs.RightDirection.DotProduct(U), uw = vs.UpDirection.DotProduct(Wv);
return new { ok = true, view = vs.Name, id = vs.Id.Value, orientation = tried.Trim(), right_u = Math.Round(ru, 3), up_w = Math.Round(uw, 3), view_dir_z = Math.Round(vs.ViewDirection.Z, 1), hidden = others.Count, labels = made, log };
