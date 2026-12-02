// apply.cs -- APPLY the standard to the active model: one transaction, idempotent, refusals named. Generalised from the
// project gate (a15c864): the frame is the layout's title block family, not a stock-geometry frame.
//
//   bim revit exec --instance <id> --file .standards/project-core/revit/apply.cs --args-json '{"spec":"<project>/model/standards/standard.json"}'
//   dry run:  add --rollback and "dry": true (the report file is not written)
//   revert:   --args-json '{"spec":"...","revert":true}' (the newest model/out/reports/apply-*.json; or "report":"<path>")
//
// Runs in the exec's auto transaction (so --rollback works). Calls the same Check() as check.cs (the CHECK region is
// byte-identical and verified at run time), then fixes only what drifted, inside one SubTransaction:
//   frame.family     LoadFamily(<rfa>), overwrite; refused frame-stale if its standard_rev still differs from the layout
//   frame.instances  Element.ChangeTypeId(every scope title block -> the layout family type) in one call
// Any blocked item (overlap, frame-not-built, planned-at-final, ...) refuses EVERYTHING: changed: [], the model untouched.
// After the swap it re-reads every sheet: title-block bbox within 0.25 pt and every viewport's GetBoxCenter exactly
// equal, or the sub-transaction is rolled back and the reply says why. The stock family stays loaded (purge is later).
// Reply: {ok, changed: [...], refused: [...], before: {...}, a2: [...], report}. A second run replies changed: [].
using System.IO;
using System.Text;
using System.Text.Json;

// <<<shared:REV  (byte-identical in check.cs and apply.cs; each refuses to run if they differ)
string SpecArg() {
    var s = args != null && args.ContainsKey("spec") && args["spec"] != null ? args["spec"].ToString() : "";
    if (s == "") throw new ArgumentException("args.spec is required: the path of model/standards/standard.json");
    return Path.GetFullPath(s);
}
string Canon(JsonElement e) {
    switch (e.ValueKind) {
        case JsonValueKind.Object:
            return "{" + string.Join(",", e.EnumerateObject().OrderBy(p => p.Name, StringComparer.Ordinal)
                .Select(p => JsonSerializer.Serialize(p.Name) + ":" + Canon(p.Value))) + "}";
        case JsonValueKind.Array: return "[" + string.Join(",", e.EnumerateArray().Select(Canon)) + "]";
        default: return e.GetRawText();
    }
}
// SHA256 is not referenceable from the exec sandbox (CS1069, type forwarded); the runtime type is reached by name
string Sha(byte[] b) => Convert.ToHexString((byte[])Type.GetType("System.Security.Cryptography.SHA256, System.Security.Cryptography", true)
    .GetMethod("HashData", new[] { typeof(byte[]) }).Invoke(null, new object[] { b })).ToLowerInvariant();
string Text(string path) => File.ReadAllText(path).Replace("\r\n", "\n");
string Region(string text, string name) {
    int a = text.IndexOf("// <<<shared:" + name), b = text.IndexOf("// >>>shared:" + name);
    if (a < 0 || b < a) throw new InvalidOperationException("shared region " + name + " missing");
    return text.Substring(a, b - a);
}
void SameShared(string scriptDir, string[] files, string name) {
    var first = Region(Text(Path.Combine(scriptDir, files[0])), name);
    foreach (var f in files.Skip(1))
        if (Region(Text(Path.Combine(scriptDir, f)), name) != first)
            throw new InvalidOperationException("shared-drift: region " + name + " of " + f + " differs from " + files[0]);
}
double[] Nums(JsonElement e) => e.EnumerateArray().Select(x => x.GetDouble()).ToArray();
// standard chain: firm < client < project. Objects merge key by key, scalars and lists replace, a key ending '+' appends.
System.Text.Json.Nodes.JsonNode MergeNode(System.Text.Json.Nodes.JsonNode a, System.Text.Json.Nodes.JsonNode b) {
    if (a is System.Text.Json.Nodes.JsonObject ao && b is System.Text.Json.Nodes.JsonObject bo) {
        var r = (System.Text.Json.Nodes.JsonObject)ao.DeepClone();
        foreach (var kv in bo) {
            var key = kv.Key; var val = kv.Value?.DeepClone();
            if (key.EndsWith("+")) {
                var k = key.Substring(0, key.Length - 1);
                if (r[k] is System.Text.Json.Nodes.JsonArray ra && val is System.Text.Json.Nodes.JsonArray va) { foreach (var x in va) ra.Add(x?.DeepClone()); }
                else r[k] = val;
            } else if (r[key] is System.Text.Json.Nodes.JsonObject && val is System.Text.Json.Nodes.JsonObject) r[key] = MergeNode(r[key], val);
            else r[key] = val;
        }
        return r;
    }
    return b.DeepClone();
}
System.Text.Json.Nodes.JsonNode ResolveStd(string path) {
    var node = System.Text.Json.Nodes.JsonNode.Parse(File.ReadAllText(path));
    var obj = node.AsObject();
    if (obj["extends"] is System.Text.Json.Nodes.JsonValue ev && ev.TryGetValue<string>(out var ext)) {
        obj.Remove("extends");
        var parent = ResolveStd(Path.GetFullPath(Path.Combine(Path.GetDirectoryName(path), ext)));
        return MergeNode(parent, node);
    }
    return node;
}
// >>>shared:REV

// <<<shared:CHECK  (byte-identical in check.cs and apply.cs)
if (doc == null) throw new InvalidOperationException("no active document");
var specPath = SpecArg();
var specDir = Path.GetDirectoryName(specPath);
var projRoot = Path.GetFullPath(Path.Combine(specDir, "..", ".."));
string ArgS(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
bool ArgB(string k) => ArgS(k).ToLowerInvariant() == "true";
var scriptDir = ArgS("scripts") != "" ? ArgS("scripts") : Path.Combine(projRoot, ".standards", "project-core", "revit");
SameShared(scriptDir, new[] { "check.cs", "apply.cs" }, "REV");
SameShared(scriptDir, new[] { "check.cs", "apply.cs" }, "CHECK");
var spec = JsonDocument.Parse(ResolveStd(specPath).ToJsonString()).RootElement;
bool final = ArgB("final");
// the layout is the single source for the frame and the strip: args.layout (a path), else layout-<spec.layout>.json
// in the standard's folder, else any .standards/<profile>/sheet/ folder of the project
var layoutName = spec.TryGetProperty("layout", out var lnm) && lnm.ValueKind == JsonValueKind.String ? lnm.GetString() : "ansi-b";
JsonElement LoadLayout() {
    var cands = new List<string>();
    if (ArgS("layout") != "") cands.Add(Path.GetFullPath(ArgS("layout")));
    cands.Add(Path.Combine(specDir, "layout-" + layoutName + ".json"));
    var sd = Path.Combine(projRoot, ".standards");
    if (Directory.Exists(sd)) foreach (var d in Directory.GetDirectories(sd)) cands.Add(Path.Combine(d, "sheet", "layout-" + layoutName + ".json"));
    var hit = cands.FirstOrDefault(File.Exists);
    if (hit == null) throw new FileNotFoundException("layout '" + layoutName + "' not found; looked in: " + string.Join("; ", cands));
    return JsonDocument.Parse(File.ReadAllText(hit)).RootElement.Clone();
}
var lay = LoadLayout();
var famName = lay.GetProperty("family").GetString();
var prefix = lay.TryGetProperty("text_prefix", out var tpx) ? tpx.GetString() : "ec-";
// replaces: a LIST of stock title-block families to swap out (probe.cs lists every stock one in the model)
var replaces = spec.TryGetProperty("title_block", out var tbs0) && tbs0.TryGetProperty("replaces", out var rp) && rp.ValueKind == JsonValueKind.Array
    ? rp.EnumerateArray().Select(x => x.GetString()).ToHashSet() : new HashSet<string>();
// sheet.set entries are a number or {number, name, planned}
var setSheets = spec.GetProperty("sheet").GetProperty("set").EnumerateArray()
    .Select(x => x.ValueKind == JsonValueKind.String ? x.GetString() : x.GetProperty("number").GetString()).ToList();
var rev = Sha(Encoding.UTF8.GetBytes(Canon(lay)));
var rfa = ArgS("rfa") != "" ? ArgS("rfa") : Path.Combine(projRoot, "model", "out", famName + ".rfa");
const double PT = 1.0 / 864.0, IN = 1.0 / 12.0, TOL = 0.25 * PT;
var size = Nums(lay.GetProperty("sheet").GetProperty("size_in")).Select(v => v * IN).ToArray();
// origin offset per layout, recorded in the standard (probe.cs offset_min prints it; mandatory per stock size)
var off = spec.TryGetProperty("origin_offsets_ft", out var oo) && oo.TryGetProperty(layoutName, out var oa) ? Nums(oa) : new double[] { 0, 0 };
double bt, bb2;
var bj = lay.GetProperty("border_in");
if (bj.ValueKind == JsonValueKind.Array) { bt = bj[1].GetDouble(); bb2 = bj[3].GetDouble(); }
else { bt = bb2 = bj.GetDouble(); }
var strip = lay.GetProperty("strip");
double sX0 = strip.GetProperty("x0").GetDouble() * IN, sX1 = strip.GetProperty("x1").GetDouble() * IN;
double sBot = bb2 * IN, sTop = bt * IN;
double R6(double v) => Math.Round(v, 6);
double[] Box(XYZ a, XYZ b) => new[] { a.X, a.Y, b.X, b.Y };
double[] Round(double[] a) => a.Select(R6).ToArray();

// the scope: every sheet carrying a replaced family or the layout family; per sheet its title blocks
List<(ViewSheet sheet, List<FamilyInstance> tbs)> Scope() =>
    new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>().Where(s => !s.IsPlaceholder)
        .Select(s => (s, new FilteredElementCollector(doc, s.Id).OfCategory(BuiltInCategory.OST_TitleBlocks)
            .WhereElementIsNotElementType().Cast<FamilyInstance>().ToList()))
        .Where(x => x.Item2.Any(t => replaces.Contains(t.Symbol.FamilyName) || t.Symbol.FamilyName == famName))
        .OrderBy(x => x.Item1.SheetNumber).ToList();
// snapshot: what must not move when the type changes
Dictionary<string, object> Snap(ViewSheet s, List<FamilyInstance> tbs) => new Dictionary<string, object> {
    ["sheet"] = s.SheetNumber,
    ["title_blocks"] = tbs.Select(t => { var bb = t.get_BoundingBox(s); return new Dictionary<string, object> {
        ["id"] = t.Id.Value, ["family"] = t.Symbol.FamilyName, ["type_id"] = t.GetTypeId().Value,
        ["bbox"] = Box(bb.Min, bb.Max) }; }).ToList(),
    ["viewports"] = s.GetAllViewports().Select(id => doc.GetElement(id) as Viewport).Where(v => v != null)
        .Select(v => new Dictionary<string, object> { ["id"] = v.Id.Value, ["center"] = new[] { v.GetBoxCenter().X, v.GetBoxCenter().Y } }).ToList(),
};
// StripAllowed: the text fill_sheet.cs writes into the strip (a text note whose type starts with layout.text_prefix,
// the ec-strip content) belongs there; everything else that crosses the strip is a violation
bool StripAllowed(Element e) => e is TextNote tn && tn.TextNoteType != null && tn.TextNoteType.Name.StartsWith(prefix, StringComparison.Ordinal);
// the overlap gate: positive-area intersection with layout.strip (anchored on the title block's own bbox) = violation
List<Dictionary<string, object>> Gate(ViewSheet s, double[] tb) {
    double gx0 = tb[0] + sX0, gx1 = tb[0] + sX1, gy0 = tb[1] + sBot, gy1 = tb[3] - sTop;
    var hits = new List<Dictionary<string, object>>();
    void Test(Element e, string kind, double[] b) {
        double ix0 = Math.Max(b[0], gx0), ix1 = Math.Min(b[2], gx1), iy0 = Math.Max(b[1], gy0), iy1 = Math.Min(b[3], gy1);
        if (ix1 - ix0 > 1e-9 && iy1 - iy0 > 1e-9)
            hits.Add(new Dictionary<string, object> { ["sheet"] = s.SheetNumber, ["element"] = e.Id.Value, ["kind"] = kind,
                ["overlap_ft"] = Round(new[] { ix0, iy0, ix1, iy1 }) });
    }
    foreach (var e in new FilteredElementCollector(doc, s.Id).WhereElementIsNotElementType()) {
        if (e.OwnerViewId != s.Id || e.Category == null) continue;
        if (e.Category.BuiltInCategory == BuiltInCategory.OST_TitleBlocks) continue;
        if (StripAllowed(e)) continue;
        if (e is Viewport vp) {
            // "viewport" = the view's crop region on the sheet (projection space = view coords / scale); GetBoxOutline
            // also spans annotation drawn past the crop (a section line to the page edge), tested as its own kind.
            var v = (View)doc.GetElement(vp.ViewId);
            var o = vp.GetBoxOutline();
            if (v.CropBoxActive) {
                var t = vp.GetProjectionToSheetTransform(); var inv = v.CropBox.Transform.Inverse;
                var pts = v.GetCropRegionShapeManager().GetCropShape().SelectMany(l => l.Select(c => c.GetEndPoint(0)))
                    .Select(p => { var q = inv.OfPoint(p); return t.OfPoint(new XYZ(q.X / v.Scale, q.Y / v.Scale, 0)); }).ToList();
                Test(e, "viewport", new[] { pts.Min(p => p.X), pts.Min(p => p.Y), pts.Max(p => p.X), pts.Max(p => p.Y) });
                Test(e, "viewport-annotation", Box(o.MinimumPoint, o.MaximumPoint));
            } else Test(e, "viewport", Box(o.MinimumPoint, o.MaximumPoint));
            try { var l = vp.GetLabelOutline(); if (l != null && !l.IsEmpty) Test(e, "viewport-label", Box(l.MinimumPoint, l.MaximumPoint)); } catch { }
            continue;
        }
        if (e is ScheduleSheetInstance si && si.IsTitleblockRevisionSchedule) continue; // rides on the title block
        var bb = e.get_BoundingBox(s);
        if (bb == null) continue;
        Test(e, e is ScheduleSheetInstance ? "schedule" : e.Category.Name, Box(bb.Min, bb.Max));
    }
    return hits;
}
// static-text-drift: the title block FAMILY holds static words (firm block, field labels, the note). They come from the layout
// (rows.label/label2 + static[].text); a family built from an older layout keeps the old words and no frame check sees that.
// EditFamily needs no open transaction, so this runs only under --no-transaction (check.cs); apply's transaction skips it.
// The firm block text ("FIRM NAME" in the layout) is replaced per project by set_firm.cs, so one unmatched note is the firm.
Dictionary<string, object> StaticTextDrift(Family f) {
    if (doc.IsModifiable) return null;
    var want = new List<string>();
    if (lay.TryGetProperty("rows", out var rws) && rws.ValueKind == JsonValueKind.Array)
        foreach (var r in rws.EnumerateArray()) foreach (var k in new[] { "label", "label2" })
            if (r.TryGetProperty(k, out var lb) && lb.ValueKind == JsonValueKind.String) want.Add(lb.GetString().Trim());
    var firmText = "";
    if (lay.TryGetProperty("static", out var sts) && sts.ValueKind == JsonValueKind.Array)
        foreach (var s in sts.EnumerateArray()) {
            var tx = s.GetProperty("text").GetString().Trim();
            if (s.GetProperty("row").GetString() == "brand" && tx == "FIRM NAME") firmText = tx; else want.Add(tx);
        }
    Document fd = null;
    try {
        fd = doc.EditFamily(f);
        var have = new FilteredElementCollector(fd).OfClass(typeof(TextNote)).Cast<TextNote>().Select(n => n.Text.Trim()).ToList();
        var extra = new List<string>(have); var missing = new List<string>();
        foreach (var w in want) { if (!extra.Remove(w)) missing.Add(w); }
        if (firmText != "" && extra.Count > 0) extra.RemoveAt(0);   // the firm name the project set (any text on the brand row)
        if (extra.Count == 0 && missing.Count == 0) return null;
        return new Dictionary<string, object> { ["item"] = "static-text-drift", ["expected"] = want, ["actual"] = have, ["extra"] = extra, ["missing"] = missing, ["fixable"] = false };
    } catch (Exception) { return null; }
    finally { if (fd != null) fd.Close(false); }
}
Dictionary<string, object> Check() {
    var drift = new List<Dictionary<string, object>>();
    var blocked = new List<Dictionary<string, object>>();
    var warnings = new List<Dictionary<string, object>>();
    var scope = Scope();
    var existing = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>().Where(s => !s.IsPlaceholder).Select(s => s.SheetNumber).ToHashSet();
    // a sheet of sheet.set that does not exist yet is "planned" (a warning); --final makes it an error
    foreach (var n in setSheets.Where(n => !existing.Contains(n))) {
        var row = new Dictionary<string, object> { ["item"] = "sheet.set", ["reason"] = "planned", ["sheet"] = n,
            ["detail"] = "listed in sheet.set, not in the model yet" };
        if (final) { row["reason"] = "planned-at-final"; blocked.Add(row); } else warnings.Add(row);
    }
    foreach (var n in setSheets.Where(n => existing.Contains(n) && !scope.Any(x => x.sheet.SheetNumber == n)))
        blocked.Add(new Dictionary<string, object> { ["item"] = "sheet.set", ["reason"] = "not-in-scope", ["sheet"] = n,
            ["detail"] = "a sheet of sheet.set has no title block of title_block.replaces or the layout family" });
    var sym = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_TitleBlocks)
        .Cast<FamilySymbol>().FirstOrDefault(t => t.FamilyName == famName);
    var loadedRev = sym?.LookupParameter("standard_rev")?.AsString();
    if (sym == null || (loadedRev != null && loadedRev != rev)) {
        drift.Add(new Dictionary<string, object> { ["item"] = "frame.family", ["expected"] = famName + " standard_rev " + rev,
            ["actual"] = sym == null ? "not loaded" : "standard_rev " + loadedRev, ["fixable"] = File.Exists(rfa) });
        if (!File.Exists(rfa))
            blocked.Add(new Dictionary<string, object> { ["item"] = "frame.family", ["reason"] = "frame-not-built", ["detail"] = "build the title block from the layout: " + rfa + " is missing" });
    }
    var all = scope.SelectMany(x => x.tbs).ToList();
    if (sym != null) { var std = StaticTextDrift(sym.Family); if (std != null) drift.Add(std); }
    var notFrame = all.Where(t => t.Symbol.FamilyName != famName).ToList();
    var violations = new List<Dictionary<string, object>>();
    var badBox = new List<object>();
    foreach (var (s, tbs) in scope) {
        if (tbs.Count != 1) { blocked.Add(new Dictionary<string, object> { ["item"] = "frame.instances", ["reason"] = "title-blocks-per-sheet", ["sheet"] = s.SheetNumber, ["count"] = tbs.Count }); continue; }
        var t = tbs[0]; var bb = t.get_BoundingBox(s); var lp = (t.Location as LocationPoint).Point;
        var want = new[] { lp.X + off[0], lp.Y + off[1], lp.X + off[0] + size[0], lp.Y + off[1] + size[1] };
        var got = Box(bb.Min, bb.Max);
        if (Enumerable.Range(0, 4).Any(i => Math.Abs(got[i] - want[i]) > TOL)) badBox.Add(new { sheet = s.SheetNumber, bbox = Round(got), expected = Round(want) });
        violations.AddRange(Gate(s, got));
    }
    // gate.waivers: [{sheet, element, kind, reason}] -- an exact hit the project accepted; reported every run, never silent
    var waivers = spec.TryGetProperty("gate", out var gt) && gt.TryGetProperty("waivers", out var wv) ? wv.EnumerateArray().ToList() : new List<JsonElement>();
    bool Waived(Dictionary<string, object> h, JsonElement w) => w.GetProperty("sheet").GetString() == (string)h["sheet"]
        && w.GetProperty("element").GetInt64() == (long)h["element"] && w.GetProperty("kind").GetString() == (string)h["kind"];
    var waived = violations.Where(h => waivers.Any(w => Waived(h, w))).ToList();
    var unusedWaivers = waivers.Where(w => !violations.Any(h => Waived(h, w))).Select(w => w.GetRawText()).ToList();
    violations = violations.Except(waived).ToList();
    if (notFrame.Count > 0)
        drift.Add(new Dictionary<string, object> { ["item"] = "frame.instances", ["expected"] = all.Count + "/" + all.Count + " " + famName,
            ["actual"] = (all.Count - notFrame.Count) + "/" + all.Count, ["fixable"] = violations.Count == 0,
            ["types"] = notFrame.GroupBy(t => t.Symbol.FamilyName).ToDictionary(g => g.Key, g => g.Count()) });
    if (badBox.Count > 0)
        drift.Add(new Dictionary<string, object> { ["item"] = "frame.bbox", ["expected"] = "origin_offsets_ft[" + layoutName + "] .. + layout size_in, +-0.25 pt", ["actual"] = badBox, ["fixable"] = false });
    if (violations.Count > 0)
        blocked.Add(new Dictionary<string, object> { ["item"] = "frame.instances", ["reason"] = "overlap", ["violations"] = violations });
    return new Dictionary<string, object> {
        ["ok"] = drift.Count == 0 && blocked.Count == 0, ["standard_rev"] = rev, ["final"] = final, ["drift"] = drift, ["blocked"] = blocked, ["warnings"] = warnings,
        ["waived"] = waived, ["waivers_unused"] = unusedWaivers,
        ["scope_sheets"] = scope.Count, ["set_in_scope"] = setSheets.Count(n => scope.Any(x => x.sheet.SheetNumber == n)) + "/" + setSheets.Count,
        ["frame_instances"] = (all.Count - notFrame.Count) + "/" + all.Count,
        ["set_frame_instances"] = scope.Where(x => setSheets.Contains(x.sheet.SheetNumber)).SelectMany(x => x.tbs).Count(t => t.Symbol.FamilyName == famName) + "/" + setSheets.Count,
    };
}
// >>>shared:CHECK

class Overwrite : IFamilyLoadOptions {
    public bool OnFamilyFound(bool familyInUse, out bool overwriteParameterValues) { overwriteParameterValues = true; return true; }
    public bool OnSharedFamilyFound(Family sharedFamily, bool familyInUse, out FamilySource source, out bool overwriteParameterValues) {
        source = FamilySource.Family; overwriteParameterValues = true; return true;
    }
}

var reportsDir = Path.Combine(projRoot, "model", "out", "reports");
bool dry = ArgB("dry");

// compare two snapshots of the same sheets: bbox within TOL, viewport centers exactly equal
List<Dictionary<string, object>> Compare(List<Dictionary<string, object>> a, List<Dictionary<string, object>> b, out bool same) {
    same = true;
    var rows = new List<Dictionary<string, object>>();
    var bs = b.ToDictionary(x => (string)x["sheet"]);
    foreach (var x in a) {
        var y = bs[(string)x["sheet"]];
        var ta = (List<Dictionary<string, object>>)x["title_blocks"]; var tb = (List<Dictionary<string, object>>)y["title_blocks"];
        double d = 0;
        for (int i = 0; i < ta.Count && i < tb.Count; i++) { var p = (double[])ta[i]["bbox"]; var q = (double[])tb[i]["bbox"]; for (int k = 0; k < 4; k++) d = Math.Max(d, Math.Abs(p[k] - q[k])); }
        var va = (List<Dictionary<string, object>>)x["viewports"]; var vb = ((List<Dictionary<string, object>>)y["viewports"]).ToDictionary(v => (long)v["id"]);
        int moved = va.Count(v => !vb.ContainsKey((long)v["id"]) || ((double[])v["center"])[0] != ((double[])vb[(long)v["id"]]["center"])[0]
                                                               || ((double[])v["center"])[1] != ((double[])vb[(long)v["id"]]["center"])[1]);
        bool ok = ta.Count == tb.Count && d <= TOL && moved == 0 && va.Count == vb.Count;
        if (!ok) same = false;
        rows.Add(new Dictionary<string, object> { ["sheet"] = x["sheet"], ["bbox_max_delta_pt"] = Math.Round(d / PT, 4),
            ["viewports"] = va.Count, ["viewports_moved"] = moved, ["ok"] = ok });
    }
    return rows;
}

var scope = Scope();
var before = scope.Select(x => Snap(x.sheet, x.tbs)).ToList();
var changed = new List<string>();
var refused = new List<object>();
List<Dictionary<string, object>> a2 = null;
string reportPath = null;

if (ArgB("revert")) {
    // put every instance back on the type the apply report recorded (the stock family is still loaded)
    reportPath = ArgS("report") != "" ? ArgS("report") : Directory.Exists(reportsDir)
        ? Directory.GetFiles(reportsDir, "apply-*.json").OrderBy(p => p, StringComparer.Ordinal).LastOrDefault() : null;
    if (reportPath == null) throw new InvalidOperationException("revert: no apply report in " + reportsDir);
    var rep = JsonDocument.Parse(File.ReadAllText(reportPath)).RootElement;
    var back = rep.GetProperty("instances").EnumerateArray()
        .Select(e => (id: new ElementId(e.GetProperty("id").GetInt64()), old: new ElementId(e.GetProperty("old_type_id").GetInt64()))).ToList();
    var missing = back.Where(x => doc.GetElement(x.id) == null || doc.GetElement(x.old) == null).Select(x => x.id.Value).ToList();
    if (missing.Count > 0) refused.Add(new { item = "revert", reason = "missing-elements", ids = missing });
    else {
        var st = new SubTransaction(doc); st.Start();
        int n = 0;
        foreach (var g in back.Where(x => doc.GetElement(x.id).GetTypeId() != x.old).GroupBy(x => x.old)) {
            Element.ChangeTypeId(doc, g.Select(x => x.id).ToList(), g.Key); n += g.Count();
        }
        doc.Regenerate();
        var after = Scope().Where(x => before.Any(b => (string)b["sheet"] == x.sheet.SheetNumber)).Select(x => Snap(x.sheet, x.tbs)).ToList();
        a2 = Compare(before, after, out bool same);
        if (!same) { st.RollBack(); refused.Add(new { item = "revert", reason = "moved", detail = "bbox or viewport moved: rolled back" }); }
        else { st.Commit(); if (n > 0) changed.Add("revert:" + n); }
    }
    return JsonSerializer.Serialize(new { ok = refused.Count == 0, mode = "revert", report = reportPath, changed, refused, a2 });
}

var c = Check();
var drift = (List<Dictionary<string, object>>)c["drift"];
var blocked = (List<Dictionary<string, object>>)c["blocked"];
var instances = scope.SelectMany(x => x.tbs).Select(t => new { id = t.Id.Value, sheet = doc.GetElement(t.OwnerViewId) is ViewSheet vs ? vs.SheetNumber : "?",
    old_family = t.Symbol.FamilyName, old_type_id = t.GetTypeId().Value }).ToList();
if (blocked.Count > 0) {
    refused.AddRange(blocked);
} else if (drift.Any(d => !(bool)d["fixable"])) {
    refused.AddRange(drift.Where(d => !(bool)d["fixable"]).Select(d => new Dictionary<string, object> { ["item"] = d["item"], ["reason"] = "not-fixable", ["drift"] = d }));
} else if (drift.Count > 0) {
    var st = new SubTransaction(doc); st.Start();
    string why = null;
    FamilySymbol sym = null;
    if (drift.Any(d => (string)d["item"] == "frame.family")) {
        doc.LoadFamily(rfa, new Overwrite(), out Family fam);
        changed.Add("frame.family");
    }
    sym = new FilteredElementCollector(doc).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_TitleBlocks)
        .Cast<FamilySymbol>().FirstOrDefault(t => t.FamilyName == famName);
    if (sym == null) why = "frame-not-loaded: " + rfa;
    else {
        var lr = sym.LookupParameter("standard_rev")?.AsString();
        if (lr != null && lr != rev) why = "frame-stale: " + rfa + " carries standard_rev " + lr + ", the layout is " + rev + " -- rebuild the title block from the layout";
    }
    if (why == null) {
        if (!sym.IsActive) sym.Activate();
        var ids = scope.SelectMany(x => x.tbs).Where(t => t.GetTypeId() != sym.Id).Select(t => t.Id).ToList();
        if (ids.Count > 0) {
            Element.ChangeTypeId(doc, ids, sym.Id);
            changed.Add("frame.instances");
        }
        doc.Regenerate();
        var after = Scope().Select(x => Snap(x.sheet, x.tbs)).ToList();
        a2 = Compare(before, after, out bool same);
        var notFrame = Scope().SelectMany(x => x.tbs).Count(t => t.GetTypeId() != sym.Id);
        if (!same) why = "moved: a title-block bbox or a viewport center changed (see a2)";
        else if (notFrame > 0) why = "swap-incomplete: " + notFrame + " title blocks are not the layout family after ChangeTypeId";
    }
    if (why != null) { st.RollBack(); changed.Clear(); refused.Add(new { item = "frame", reason = why }); }
    else st.Commit();
}
if (changed.Count > 0 && !dry) {
    Directory.CreateDirectory(reportsDir);
    reportPath = Path.Combine(reportsDir, "apply-" + DateTime.UtcNow.ToString("yyyyMMddTHHmmssZ") + ".json");
    File.WriteAllText(reportPath, JsonSerializer.Serialize(new { spec = specPath, standard_rev = rev, model = doc.PathName, changed, instances, before, a2 },
        new JsonSerializerOptions { WriteIndented = true }));
}
return JsonSerializer.Serialize(new { ok = refused.Count == 0, dry, changed, refused,
    before = new { frame_instances = c["frame_instances"], set_frame_instances = c["set_frame_instances"], drift = drift.Select(d => d["item"]).ToList() },
    warnings = c["warnings"], a2, report = reportPath });
