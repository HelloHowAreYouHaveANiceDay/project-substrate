// template.cs -- finish the ec-model project template (.rte) built by sheet/project_template.cs.
//
//   bim revit exec --instance <id> --allow-no-doc --no-transaction --timeout 300 --dismiss-stale-dialogs \
//       --file revit/template.cs --args-json '{"rte":"<out>/<family>.rte","bindings":"params/bindings.json","params":"params/EC_SharedParams.txt"}'
//
// Opens the .rte as a document and adds: the EC_* shared-parameter bindings (bindings.json, OST_Subdivision included),
// the ECK_* key parameters, 12 view templates, the `EC Conflicts` and `EC Sources` key schedules (ST-6), the stock
// "Schedule Default" text type at 3/32" (ST-5), and the phases rename when the UI step already added them. Then saves the
// .rte. Phases and the seed legend (ST-4) cannot be created by the API: revit/phases_ui.py drives those two dialogs.
// Reply: {ok, bound, refused, key_params, view_templates, schedules, text_type, phases, legends, warnings}.
// Re-running is safe: every item is looked up by name first.
using System.IO;
using System.Text.Json;

Func<string, string> A = k => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string rte = A("rte"), bindingsPath = A("bindings"), spf = A("params");
if (rte == "" || bindingsPath == "" || spf == "") return new { ok = false, error = "args.rte, args.bindings and args.params are required" };
if (!File.Exists(rte)) return new { ok = false, error = "rte not found", rte };

var warnings = new List<string>();
var bound = new List<string>(); var refused = new List<string>(); var keyParams = new List<string>();
var viewTemplates = new List<string>(); var schedules = new List<string>(); var legends = new List<string>();
string textType = "", phases = "";
Document t = null;
string fatal = null;
try {
    t = app.OpenDocumentFile(rte);
    // ---- 1. EC_* shared parameters -------------------------------------------------------------------------------
    string oldSpf = app.SharedParametersFilename;
    var B = JsonDocument.Parse(File.ReadAllText(bindingsPath)).RootElement;
    Func<string, BuiltInCategory?> cat = n => {
        if (Enum.TryParse<BuiltInCategory>(n, out var bic)) return bic;
        if (n == "OST_Subdivision") return BuiltInCategory.OST_Toposolid;   // sub-divisions are Toposolid elements with a host
        return null;
    };
    Func<string, ForgeTypeId> dt = n => n == "TEXT" ? SpecTypeId.String.Text : n == "INTEGER" ? SpecTypeId.Int.Integer : n == "YESNO" ? SpecTypeId.Boolean.YesNo : SpecTypeId.Number;
    // bind: every parameter name in `file` to the categories in `cats` (looked up by name; skip when already bound)
    Action<string, Dictionary<string, List<string>>> bind = (file, want) => {
        app.SharedParametersFilename = file;
        var df = app.OpenSharedParameterFile();
        var defs = new Dictionary<string, Definition>();
        foreach (DefinitionGroup g in df.Groups) foreach (Definition d in g.Definitions) defs[d.Name] = d;
        using (var tx = new Transaction(t, "Bind parameters")) {
            tx.Start();
            foreach (var kv in want) {
                if (!defs.ContainsKey(kv.Key)) { warnings.Add("not in shared param file: " + kv.Key); continue; }
                var cs = app.Create.NewCategorySet();
                foreach (var cn in kv.Value) {
                    var bic = cat(cn);
                    Category c = null;
                    try { if (bic != null) c = Category.GetCategory(t, bic.Value); } catch { }
                    if (c == null || !c.AllowsBoundParameters) { if (!refused.Contains(cn)) refused.Add(cn); continue; }
                    cs.Insert(c);
                }
                if (cs.IsEmpty) continue;
                var binding = app.Create.NewInstanceBinding(cs);
                bool ok = t.ParameterBindings.Contains(defs[kv.Key])
                    ? t.ParameterBindings.ReInsert(defs[kv.Key], binding, GroupTypeId.Data)
                    : t.ParameterBindings.Insert(defs[kv.Key], binding, GroupTypeId.Data);
                if (ok) bound.Add(kv.Key); else warnings.Add("binding failed: " + kv.Key);
            }
            tx.Commit();
        }
    };
    var want = new Dictionary<string, List<string>>();
    foreach (var p in B.GetProperty("parameters").EnumerateArray())
        want[p.GetProperty("name").GetString()] = p.GetProperty("categories").EnumerateArray().Select(c => c.GetString()).ToList();
    bind(spf, want);

    // ---- 2. ECK_* key parameters (one shared-param file written next to the .rte) ------------------------------------
    var eck = new[] { "ECK_Topic", "ECK_Choice", "ECK_Status", "ECK_Document", "ECK_Page", "ECK_Note" };
    string eckFile = Path.Combine(Path.GetDirectoryName(rte), "ECK_KeyParams.txt");
    var sb = new System.Text.StringBuilder();
    sb.Append("# This is a Revit shared parameter file.\n*META\tVERSION\tMINVERSION\nMETA\t2\t1\n*GROUP\tID\tNAME\nGROUP\t1\tECK\n*PARAM\tGUID\tNAME\tDATATYPE\tDATACATEGORY\tGROUP\tVISIBLE\tDESCRIPTION\tUSERMODIFIABLE\tHIDEWHENNOVALUE\n");
    foreach (var n in eck) {
        // reproducible GUID: first 16 bytes of the name's UTF-8 SHA-1, version/variant bits fixed
        var h = System.Security.Cryptography.SHA1.HashData(System.Text.Encoding.UTF8.GetBytes("ec-model/" + n));
        var gb = h.Take(16).ToArray(); gb[7] = (byte)((gb[7] & 0x0F) | 0x50); gb[8] = (byte)((gb[8] & 0x3F) | 0x80);
        sb.Append("PARAM\t" + new Guid(gb) + "\t" + n + "\tTEXT\t\t1\t1\tKey schedule column\t1\t0\n");
    }
    File.WriteAllText(eckFile, sb.ToString().Replace("\r", ""));
    var wantK = new Dictionary<string, List<string>>();
    foreach (var n in eck) wantK[n] = new List<string> { "OST_GenericModel" };
    bind(eckFile, wantK);
    keyParams.AddRange(eck);
    try { app.SharedParametersFilename = oldSpf; } catch { }

    // ---- 3. view templates ---------------------------------------------------------------------------------------
    // name -> (kind, scale, detail level). Scales are imperial: 1"=200' = 2400, 1"=40' = 480, 1/4" = 48, 1/8" = 96.
    var vt = new (string name, string kind, int scale, ViewDetailLevel dl)[] {
        ("EC-Site 200", "plan", 2400, ViewDetailLevel.Coarse), ("EC-Site Enlarged", "plan", 480, ViewDetailLevel.Medium),
        ("EC-Topo", "plan", 1200, ViewDetailLevel.Coarse), ("EC-Confidence", "plan", 480, ViewDetailLevel.Medium),
        ("EC-Phase", "plan", 480, ViewDetailLevel.Medium), ("EC-Plan 1/4", "plan", 48, ViewDetailLevel.Fine),
        ("EC-RCP", "rcp", 48, ViewDetailLevel.Medium), ("EC-Roof", "plan", 96, ViewDetailLevel.Medium),
        ("EC-Elevation", "section", 48, ViewDetailLevel.Medium), ("EC-Section", "section", 48, ViewDetailLevel.Medium),
        ("EC-Axon", "3d", 96, ViewDetailLevel.Medium), ("EC-Perspective", "persp", 96, ViewDetailLevel.Medium)
    };
    var levelId = new FilteredElementCollector(t).OfClass(typeof(Level)).FirstElementId();
    Func<string, ViewFamily, ElementId> vft = (n, f) => new FilteredElementCollector(t).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(x => x.ViewFamily == f).Id;
    foreach (var v in vt) {
        var have = new FilteredElementCollector(t).OfClass(typeof(View)).Cast<View>().FirstOrDefault(x => x.IsTemplate && x.Name == v.name);
        if (have != null) { viewTemplates.Add(v.name); continue; }
        try {
            using (var tx = new Transaction(t, "View template " + v.name)) {
                tx.Start();
                View tmp = null;
                if (v.kind == "plan") tmp = ViewPlan.Create(t, vft("", ViewFamily.FloorPlan), levelId);
                else if (v.kind == "rcp") tmp = ViewPlan.Create(t, vft("", ViewFamily.CeilingPlan), levelId);
                else if (v.kind == "3d") tmp = View3D.CreateIsometric(t, vft("", ViewFamily.ThreeDimensional));
                else if (v.kind == "persp") tmp = View3D.CreatePerspective(t, vft("", ViewFamily.ThreeDimensional));
                else {
                    var bb = new BoundingBoxXYZ();
                    bb.Transform = Transform.Identity;
                    bb.Min = new XYZ(-10, -5, 0); bb.Max = new XYZ(10, 5, 10);
                    tmp = ViewSection.CreateSection(t, vft("", ViewFamily.Section), bb);
                }
                tmp.DetailLevel = v.dl;
                if (v.kind != "persp") { try { tmp.Scale = v.scale; } catch { } }
                var tv = tmp.CreateViewTemplate();
                tv.Name = v.name;
                t.Delete(tmp.Id);
                tx.Commit();
            }
            viewTemplates.Add(v.name);
        } catch (Exception ex) { warnings.Add("view template " + v.name + ": " + ex.GetType().Name + " " + ex.Message); }
    }

    // ---- 4. key schedules (ST-6: ID, topic, choice, status; sources: id, document, page, note) ------------------------
    var ks = new (string name, string[] cols)[] {
        ("EC Conflicts", new[] { "Key Name", "ECK_Topic", "ECK_Choice", "ECK_Status" }),
        ("EC Sources", new[] { "Key Name", "ECK_Document", "ECK_Page", "ECK_Note" })
    };
    foreach (var s in ks) {
        if (new FilteredElementCollector(t).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().Any(x => x.Name == s.name)) { schedules.Add(s.name); continue; }
        try {
            using (var tx = new Transaction(t, "Key schedule " + s.name)) {
                tx.Start();
                var vs = ViewSchedule.CreateKeySchedule(t, new ElementId(BuiltInCategory.OST_GenericModel));
                vs.Name = s.name;
                var def = vs.Definition;
                var fields = def.GetSchedulableFields();
                var present = new HashSet<string>();
                for (int fi = 0; fi < def.GetFieldCount(); fi++) present.Add(def.GetField(fi).GetName());
                foreach (var col in s.cols) {
                    if (present.Contains(col)) continue;   // a key schedule starts with its Key Name field
                    var sf = fields.FirstOrDefault(f => f.GetName(t) == col);
                    if (sf == null) { warnings.Add(s.name + ": no field " + col); continue; }
                    def.AddField(sf);
                }
                tx.Commit();
            }
            schedules.Add(s.name);
        } catch (Exception ex) { warnings.Add("schedule " + s.name + ": " + ex.GetType().Name + " " + ex.Message); }
    }

    // ---- 5. "Schedule Default" text type = 3/32" (ST-5) -----------------------------------------------------------------
    using (var tx = new Transaction(t, "Schedule Default 3/32")) {
        tx.Start();
        var sd = new FilteredElementCollector(t).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().FirstOrDefault(x => x.Name == "Schedule Default");
        // the purge in project_template.cs drops an unused "Schedule Default"; recreate it from any text type
        if (sd == null) sd = new FilteredElementCollector(t).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().First().Duplicate("Schedule Default") as TextNoteType;
        if (sd == null) warnings.Add("no Schedule Default text type");
        else { sd.get_Parameter(BuiltInParameter.TEXT_SIZE).Set(3.0 / 32.0 / 12.0); textType = sd.Name + " " + Math.Round(sd.get_Parameter(BuiltInParameter.TEXT_SIZE).AsDouble() * 12 * 32, 3) + "/32 in"; }
        tx.Commit();
    }

    // ---- 6. phases and legend: report what is there (phases_ui.py creates them) -----------------------------------------
    phases = string.Join("|", new FilteredElementCollector(t).OfClass(typeof(Phase)).Select(x => x.Name));
    foreach (var v in new FilteredElementCollector(t).OfClass(typeof(View)).Cast<View>().Where(x => x.ViewType == ViewType.Legend)) legends.Add(v.Name);

    t.SaveAs(rte, new SaveAsOptions { OverwriteExistingFile = true, Compact = true });
    t.Close(false);
} catch (Exception ex) {
    fatal = ex.GetType().Name + ": " + ex.Message;
    try { if (t != null) t.Close(false); } catch { }
}
if (fatal != null) return new { ok = false, stage = "template", error = fatal, warnings };
bool good = viewTemplates.Count == 12 && schedules.Count == 2 && bound.Count >= 20;
return new { ok = good, bound = bound.Count, refused, key_params = keyParams.Count, view_templates = viewTemplates, schedules, text_type = textType, phases, legends, warnings, sizeKB = new FileInfo(rte).Length / 1024 };
