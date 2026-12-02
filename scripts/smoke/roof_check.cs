// roof_check.cs -- smoke helper: for building <bid> (Comments key "SH:<bid>:"), report the roof's bounding box against the walls.
//   args: bid, ground, eave, ridge (feet, as in the input row)
// Returns roofMinRel/roofMaxRel (relative to ground + eave), wallTopMaxRel, gap (roof min Z minus highest wall top; > 0 = the roof
// floats above the walls), sloped (roof is more than 1 ft deep: thickness alone is about 0.5).
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
double N(string k) => double.Parse(A(k), System.Globalization.CultureInfo.InvariantCulture);
string pre = "SH:" + A("bid") + ":";
double eaveAbs = N("ground") + N("eave");
double roofMin = double.NaN, roofMax = double.NaN, wallTop = double.NaN; int roofs = 0, walls = 0;
foreach (var e in new FilteredElementCollector(doc).WhereElementIsNotElementType()) {
    var cm = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
    if (cm == null || cm.AsString() == null || !cm.AsString().StartsWith(pre)) continue;
    var bb = e.get_BoundingBox(null); if (bb == null) continue;
    if (e is RoofBase) { roofs++; roofMin = bb.Min.Z; roofMax = bb.Max.Z; }
    else if (e is Wall) { walls++; wallTop = double.IsNaN(wallTop) ? bb.Max.Z : Math.Max(wallTop, bb.Max.Z); }
}
if (roofs == 0 || walls == 0) return new { ok = false, error = "no roof/walls for " + A("bid"), roofs, walls };
return new { ok = true, roofs, walls, roofMinRel = Math.Round(roofMin - eaveAbs, 3), roofMaxRel = Math.Round(roofMax - eaveAbs, 3),
             wallTopMaxRel = Math.Round(wallTop - eaveAbs, 3), gap = Math.Round(roofMin - wallTop, 3), sloped = roofMax - roofMin > 1.0 };
