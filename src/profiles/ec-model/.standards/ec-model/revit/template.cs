// template.cs -- finish the ec-model project template (.rte) built by sheet/project_template.cs.
//
//   bim revit exec --instance <id> --allow-no-doc --no-transaction --timeout 300 --dismiss-stale-dialogs \
//       --file revit/template.cs --args-json '{"rte":"<out>/<family>.rte","bindings":"params/bindings.json","params":"params/EC_SharedParams.txt"}'
//
// Opens the .rte as a document and adds: the EC_* shared-parameter bindings (bindings.json, OST_Subdivision included),
// the ECK_* key parameters, 12 view templates, the `EC Conflicts` and `EC Sources` key schedules (ST-6), the stock
// "Schedule Default" text type at 3/32" (ST-5), and the phases rename when the UI step already added them. Then saves the
// .rte. Phases and the seed legend (ST-4) cannot be created by the API: revit/phases_ui.py drives those two dialogs.
// 1.1.0 adds (optional args: families = folder with EC-BuildingTag.rfa and "EC Viewport Title.rfa", family_templates = the
// Revit Family Templates\English-Imperial folder): EC_Zone/EC_Address bindings, the EC-Ext 6in generic wall, EC-Roof gable/hip,
// EC-Floor slab 4in types, EC-Door 3070 / EC-Window 4030 (from Door.rft / Window.rft), the EC-BuildingTag and EC Viewport Title
// families (loaded from args.families), the 10 ECF-* filters with overrides in the EC-Site/EC-Confidence view templates,
// object-style lineweights + EC-PropertyLine, and the seed schedules `EC Seed Schedule` + `EC Sheet List` (scripts duplicate them).
// 1.1.3 adds: the EC-NoTitle viewport type (title and extension line off), the door/window subcategory line colours set to black,
// and the EC_Permit* parameters (they ride in bindings.json). The reply gains viewport_types and subcat_colors.
// Reply: {ok, bound, refused, key_params, view_templates, schedules, text_type, phases, legends, wall_types, roof_types,
//   floor_types, families, filters, graphics, seed_schedules, blank_row, hand_steps, warnings}. hand_steps lists what the API
//   cannot do: label families and "Blank row before data" off (revit/schedule_ui.py).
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
var wallTypes = new List<string>(); var roofTypes = new List<string>(); var floorTypes = new List<string>(); var families = new List<string>();
var filters = new List<string>(); var graphics = new List<string>(); var seedSchedules = new List<string>(); var handSteps = new List<string>();
var blankRow = new Dictionary<string, string>();
var viewportTypes = new List<string>(); var subcatColors = new Dictionary<string, string>();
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

    // ---- 5b. materials and the EC wall/roof/floor types (1.1.0) --------------------------------------------------------
    Func<string, byte, byte, byte, Material> mat = (n, r, g, b) => {
        var m = new FilteredElementCollector(t).OfClass(typeof(Material)).Cast<Material>().FirstOrDefault(x => x.Name == n);
        if (m != null) return m;
        using (var tx = new Transaction(t, "Material " + n)) {
            tx.Start(); var id = Material.Create(t, n); m = (Material)t.GetElement(id); m.Color = new Color(r, g, b); tx.Commit();
        }
        return m;
    };
    var stucco = mat("EC-Stucco", 205, 190, 160); var shingle = mat("EC-Roof Shingle", 110, 112, 115); var slab = mat("EC-Slab", 170, 170, 165);
    // one layer type per name, duplicated from the first stock type of that class when absent
    Action<Type, string, Material, double> mkType = (cls, nm, m, width) => {
        var all = new FilteredElementCollector(t).OfClass(cls).Cast<ElementType>().ToList();
        var have = all.FirstOrDefault(x => x.Name == nm);
        if (have == null) {
            try {
                using (var tx = new Transaction(t, "Type " + nm)) {
                    tx.Start();
                    var made = all.First().Duplicate(nm);
                    CompoundStructure cs = null;
                    if (made is WallType wtx) cs = wtx.GetCompoundStructure(); else if (made is RoofType rtx) cs = rtx.GetCompoundStructure(); else if (made is FloorType ftx) cs = ftx.GetCompoundStructure();
                    while (cs.LayerCount > 1) cs.DeleteLayer(cs.LayerCount - 1);
                    cs.SetLayerWidth(0, width); cs.SetMaterialId(0, m.Id);
                    if (made is WallType w2) w2.SetCompoundStructure(cs); else if (made is RoofType r2) r2.SetCompoundStructure(cs); else if (made is FloorType f2) f2.SetCompoundStructure(cs);
                    tx.Commit();
                }
            } catch (Exception ex) { warnings.Add("type " + nm + ": " + ex.GetType().Name + " " + ex.Message.Split('\n')[0]); return; }
        }
        (cls == typeof(WallType) ? wallTypes : cls == typeof(RoofType) ? roofTypes : floorTypes).Add(nm);
    };
    mkType(typeof(WallType), "EC-Ext 6in generic", stucco, 0.5);
    mkType(typeof(RoofType), "EC-Roof gable", shingle, 0.5);
    mkType(typeof(RoofType), "EC-Roof hip", shingle, 0.5);
    mkType(typeof(FloorType), "EC-Floor slab 4in", slab, 1.0 / 3.0);

    // ---- 5c. object styles: lineweight hierarchy, EC-PropertyLine (dash-dot) ---------------------------------------------
    Func<string, Color> rgbOf = hex => new Color(Convert.ToByte(hex.Substring(0, 2), 16), Convert.ToByte(hex.Substring(2, 2), 16), Convert.ToByte(hex.Substring(4, 2), 16));
    using (var tx = new Transaction(t, "Object styles")) {
        tx.Start();
        var cats = t.Settings.Categories;
        Action<BuiltInCategory, int, int, string> style = (b, proj, cut, rgb) => {
            try {
                var c = cats.get_Item(b); if (c == null) return;
                if (proj > 0) c.SetLineWeight(proj, GraphicsStyleType.Projection);
                if (cut > 0 && c.GetLineWeight(GraphicsStyleType.Cut) != null) c.SetLineWeight(cut, GraphicsStyleType.Cut);
                if (rgb != null) c.LineColor = rgbOf(rgb);
                graphics.Add(b.ToString().Replace("OST_", ""));
            } catch (Exception ex) { warnings.Add("style " + b + ": " + ex.Message.Split('\n')[0]); }
        };
        // property line 7 (dash-dot) > roof/building outline 5 > walls 4/3 > ground edges 1 grey > contours 1 light grey
        style(BuiltInCategory.OST_Roofs, 5, 5, "000000"); style(BuiltInCategory.OST_Walls, 3, 4, "000000");
        style(BuiltInCategory.OST_Floors, 1, 2, "404040"); style(BuiltInCategory.OST_Rooms, 1, 0, "808080");
        style(BuiltInCategory.OST_GenericModel, 2, 0, "7F7F7F"); style(BuiltInCategory.OST_Planting, 1, 0, "3C783C");
        style(BuiltInCategory.OST_Toposolid, 1, 0, "A0A0A0"); style(BuiltInCategory.OST_Doors, 2, 2, "000000"); style(BuiltInCategory.OST_Windows, 2, 2, "000000");
        try {
            var lines = cats.get_Item(BuiltInCategory.OST_Lines);
            Category pl = null;
            foreach (Category sc in lines.SubCategories) if (sc.Name == "EC-PropertyLine") pl = sc;
            if (pl == null) pl = cats.NewSubcategory(lines, "EC-PropertyLine");
            var dd = new FilteredElementCollector(t).OfClass(typeof(LinePatternElement)).Cast<LinePatternElement>().FirstOrDefault(p => p.Name == "Dash dot");
            pl.SetLineWeight(7, GraphicsStyleType.Projection); pl.LineColor = rgbOf("000000");
            if (dd != null) pl.SetLinePatternId(dd.Id, GraphicsStyleType.Projection); else warnings.Add("no 'Dash dot' line pattern for EC-PropertyLine");
            graphics.Add("EC-PropertyLine");
        } catch (Exception ex) { warnings.Add("EC-PropertyLine: " + ex.Message.Split('\n')[0]); }
        tx.Commit();
    }

    // ---- 5d. ECF-* filters on the EC_* parameters, and their overrides in the matching view templates ----------------------
    // Parameter ids come from the bound shared parameters, so no model element is needed. Type filters match EC_BuildingType
    // A..D (the project renames or adds its own); context and confidence filters are fixed.
    Func<string, ElementId> sp = n => { var e = new FilteredElementCollector(t).OfClass(typeof(SharedParameterElement)).Cast<SharedParameterElement>().FirstOrDefault(x => x.Name == n); return e == null ? ElementId.InvalidElementId : e.Id; };
    var bldCats = new List<ElementId> { new ElementId(BuiltInCategory.OST_Roofs), new ElementId(BuiltInCategory.OST_Floors), new ElementId(BuiltInCategory.OST_Walls), new ElementId(BuiltInCategory.OST_Rooms) };
    var gmCat = new List<ElementId> { new ElementId(BuiltInCategory.OST_GenericModel) };
    var allCats = new List<ElementId>(bldCats) { new ElementId(BuiltInCategory.OST_GenericModel) };
    var fcolors = new Dictionary<string, string> { { "ECF-Type-A", "7FB3D5" }, { "ECF-Type-B", "AED6F1" }, { "ECF-Type-C", "F5B041" }, { "ECF-Type-D", "E59866" },
        { "ECF-Support", "D7BDE2" }, { "ECF-Context", "D5D8DC" }, { "ECF-Conf-measured", "27AE60" }, { "ECF-Conf-drawn", "2980B9" }, { "ECF-Conf-inferred", "F1C40F" }, { "ECF-Conf-assumed", "EC7063" } };
    using (var tx = new Transaction(t, "ECF filters")) {
        tx.Start();
        Action<string, List<ElementId>, string, object> mkFilter = (nm, cs, prm, val) => {
            if (new FilteredElementCollector(t).OfClass(typeof(ParameterFilterElement)).Cast<ParameterFilterElement>().Any(f => f.Name == nm)) { filters.Add(nm); return; }
            var pid = sp(prm);
            if (pid == ElementId.InvalidElementId) { warnings.Add("filter " + nm + ": " + prm + " is not bound"); return; }
            try {
                var rule = val is int iv ? ParameterFilterRuleFactory.CreateEqualsRule(pid, iv) : ParameterFilterRuleFactory.CreateEqualsRule(pid, (string)val);
                ParameterFilterElement.Create(t, nm, cs, new ElementParameterFilter(rule)); filters.Add(nm);
            } catch (Exception ex) { warnings.Add("filter " + nm + ": " + ex.GetType().Name + " " + ex.Message.Split('\n')[0]); }
        };
        foreach (var ty in new[] { "A", "B", "C", "D" }) mkFilter("ECF-Type-" + ty, bldCats, "EC_BuildingType", ty);
        mkFilter("ECF-Support", gmCat, "EC_Context", 0); mkFilter("ECF-Context", gmCat, "EC_Context", 1);
        foreach (var c in new[] { "measured", "drawn", "inferred", "assumed" }) mkFilter("ECF-Conf-" + c, allCats, "EC_Confidence", c);
        tx.Commit();
    }
    using (var tx = new Transaction(t, "Filter overrides in view templates")) {
        tx.Start();
        var solid = new FilteredElementCollector(t).OfClass(typeof(FillPatternElement)).Cast<FillPatternElement>().FirstOrDefault(f => f.GetFillPattern().IsSolidFill);
        var fid = new FilteredElementCollector(t).OfClass(typeof(ParameterFilterElement)).Cast<ParameterFilterElement>().ToDictionary(f => f.Name, f => f.Id);
        var map = new Dictionary<string, string[]> {
            { "EC-Site Enlarged", new[] { "ECF-Type-A", "ECF-Type-B", "ECF-Type-C", "ECF-Type-D", "ECF-Support", "ECF-Context" } },
            { "EC-Site 200", new[] { "ECF-Support", "ECF-Context" } },
            { "EC-Confidence", new[] { "ECF-Conf-measured", "ECF-Conf-drawn", "ECF-Conf-inferred", "ECF-Conf-assumed" } } };
        foreach (var kv in map) {
            var tv = new FilteredElementCollector(t).OfClass(typeof(View)).Cast<View>().FirstOrDefault(x => x.IsTemplate && x.Name == kv.Key);
            if (tv == null) continue;
            foreach (var f in kv.Value) {
                if (!fid.ContainsKey(f)) continue;
                try {
                    if (!tv.GetFilters().Contains(fid[f])) tv.AddFilter(fid[f]);
                    var o = new OverrideGraphicSettings();
                    if (solid != null) { o.SetSurfaceForegroundPatternId(solid.Id); o.SetSurfaceForegroundPatternColor(rgbOf(fcolors[f])); o.SetCutForegroundPatternId(solid.Id); o.SetCutForegroundPatternColor(rgbOf(fcolors[f])); }
                    tv.SetFilterOverrides(fid[f], o);
                } catch (Exception ex) { warnings.Add("override " + f + " in " + kv.Key + ": " + ex.Message.Split('\n')[0]); }
            }
        }
        tx.Commit();
    }

    // ---- 5e. families: door and window from the stock family templates, tag + viewport title from args.families --------------
    // Door.rft and Window.rft come from this Revit install (args.family_templates overrides the folder). The tag and the
    // viewport title carry labels, which the API cannot create: they are authored once in the family editor and committed as
    // .rfa files (args.families = the folder). Missing files are reported under hand_steps; the run still succeeds.
    string famDir = A("families"), tplDir = A("family_templates");
    Func<string> findTplDir = () => {
        var c = new List<string>();
        if (tplDir != "") c.Add(tplDir);
        if (!string.IsNullOrEmpty(app.FamilyTemplatePath)) { c.Add(Path.Combine(app.FamilyTemplatePath, "English-Imperial")); c.Add(app.FamilyTemplatePath); }
        string pd = Environment.GetEnvironmentVariable("ProgramData");
        if (!string.IsNullOrEmpty(pd)) c.Add(Path.Combine(pd, "Autodesk", "RVT " + app.VersionNumber, "Family Templates", "English-Imperial"));
        return c.FirstOrDefault(d => d != null && File.Exists(Path.Combine(d, "Door.rft")));
    };
    string scratch = Path.Combine(Path.GetDirectoryName(rte), "ec-fam"); Directory.CreateDirectory(scratch);
    Func<string, bool> haveFam = n => new FilteredElementCollector(t).OfClass(typeof(Family)).Cast<Family>().Any(f => f.Name == n);
    foreach (var (fam, tpl) in new[] { ("EC-Door 3070", "Door.rft"), ("EC-Window 4030", "Window.rft") }) {
        if (haveFam(fam)) { families.Add(fam); continue; }
        try {
            string td = findTplDir();
            if (td == null) { warnings.Add(fam + ": family templates folder not found (pass args.family_templates)"); continue; }
            var fd = app.NewFamilyDocument(Path.Combine(td, tpl));
            string path = Path.Combine(scratch, fam + ".rfa");
            fd.SaveAs(path, new SaveAsOptions { OverwriteExistingFile = true });
            fd.Close(false);
            Family loaded = null;
            using (var tx = new Transaction(t, "Load " + fam)) { tx.Start(); t.LoadFamily(path, new EcFamilyOpts(), out loaded); tx.Commit(); }
            if (loaded != null) families.Add(fam); else warnings.Add(fam + ": LoadFamily returned null");
        } catch (Exception ex) { warnings.Add(fam + ": " + ex.GetType().Name + " " + ex.Message.Split('\n')[0]); }
    }
    foreach (var fam in new[] { "EC-BuildingTag", "EC Viewport Title" }) {
        if (haveFam(fam)) { families.Add(fam); continue; }
        string f = famDir == "" ? "" : Path.Combine(famDir, fam + ".rfa");
        if (f == "" || !File.Exists(f)) { handSteps.Add("hand step: author " + fam + ".rfa in the family editor (labels cannot be made by the API), save it into args.families, rerun"); continue; }
        try {
            Family loaded = null;
            using (var tx = new Transaction(t, "Load " + fam)) { tx.Start(); t.LoadFamily(f, new EcFamilyOpts(), out loaded); tx.Commit(); }
            if (loaded != null) families.Add(fam); else warnings.Add(fam + ": LoadFamily returned null");
        } catch (Exception ex) { warnings.Add(fam + ": " + ex.GetType().Name + " " + ex.Message.Split('\n')[0]); }
    }

    // ---- 5e2. EC-NoTitle viewport type (title off, no extension line) and black door/window subcategory colours (1.1.3) ----
    // A view title is a TextNote written by the scripts, so the viewport itself must show no title (D31). The door and window
    // families come from the stock Autodesk templates and keep green Glass/Frame/Opening/Sill-Head line colours; the family files
    // stay as they are (RULES.md exception), the project subcategories are set to black here (F3).
    try {
        var vpTypes = new FilteredElementCollector(t).OfClass(typeof(ElementType)).Cast<ElementType>().Where(x => x.FamilyName == "Viewport").ToList();
        var noTitle = vpTypes.FirstOrDefault(x => x.Name == "EC-NoTitle");
        if (noTitle == null && vpTypes.Count > 0) {
            using (var tx = new Transaction(t, "EC-NoTitle viewport type")) {
                tx.Start();
                noTitle = vpTypes[0].Duplicate("EC-NoTitle");
                var pl = noTitle.get_Parameter(BuiltInParameter.VIEWPORT_ATTR_SHOW_LABEL); if (pl != null && !pl.IsReadOnly) pl.Set(0);
                var pe = noTitle.get_Parameter(BuiltInParameter.VIEWPORT_ATTR_SHOW_EXTENSION_LINE); if (pe != null && !pe.IsReadOnly) pe.Set(0);
                tx.Commit();
            }
        } else if (noTitle == null) warnings.Add("EC-NoTitle: no viewport type to duplicate");
        foreach (var vx in new FilteredElementCollector(t).OfClass(typeof(ElementType)).Cast<ElementType>().Where(x => x.FamilyName == "Viewport")) viewportTypes.Add(vx.Name);
        viewportTypes.Sort();
    } catch (Exception ex) { warnings.Add("EC-NoTitle: " + ex.GetType().Name + " " + ex.Message.Split('\n')[0]); }
    using (var tx = new Transaction(t, "Door/window subcategory colours")) {
        tx.Start();
        foreach (var bc in new[] { BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows }) {
            try {
                var parent = t.Settings.Categories.get_Item(bc);
                foreach (Category sc in parent.SubCategories) {
                    sc.LineColor = new Color(0, 0, 0);
                    subcatColors[parent.Name + "/" + sc.Name] = sc.LineColor.Red + "," + sc.LineColor.Green + "," + sc.LineColor.Blue;
                }
            } catch (Exception ex) { warnings.Add("subcategory colours " + bc + ": " + ex.Message.Split('\n')[0]); }
        }
        tx.Commit();
    }

    // ---- 5f. seed schedules: a regular schedule and a sheet list. Scripts DUPLICATE these (duplicates keep the appearance) ----
    // The "Blank row before data" appearance option has no API (every schedule created here has it ON). revit/schedule_ui.py
    // turns it off in the Schedule Properties dialog; blankRow reports what this run could verify.
    Action<ViewSchedule, string[]> addFields = (vs, cols) => {
        var def = vs.Definition; var fields = def.GetSchedulableFields();
        var present = new HashSet<string>(); for (int fi = 0; fi < def.GetFieldCount(); fi++) present.Add(def.GetField(fi).GetName());
        foreach (var c in cols) {
            if (present.Contains(c)) continue;
            var sf = fields.FirstOrDefault(f => f.GetName(t) == c);
            if (sf == null) { warnings.Add(vs.Name + ": no field " + c); continue; }
            def.AddField(sf);
        }
    };
    Func<string, bool> haveSched = n => new FilteredElementCollector(t).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().Any(x => x.Name == n);
    foreach (var nm in new[] { "EC Seed Schedule", "EC Sheet List" }) {
        if (haveSched(nm)) { seedSchedules.Add(nm); continue; }
        try {
            using (var tx = new Transaction(t, "Seed schedule " + nm)) {
                tx.Start();
                ViewSchedule vs;
                if (nm == "EC Sheet List") {
                    vs = ViewSchedule.CreateSheetList(t); vs.Name = nm;
                    addFields(vs, new[] { "Sheet Number", "Sheet Name" });
                    var def = vs.Definition; var sn = def.GetSchedulableFields().FirstOrDefault(f => f.GetName(t) == "Sheet Number");
                    if (sn != null) for (int fi = 0; fi < def.GetFieldCount(); fi++) if (def.GetField(fi).GetName() == "Sheet Number") def.AddSortGroupField(new ScheduleSortGroupField(def.GetField(fi).FieldId));
                } else {
                    vs = ViewSchedule.CreateSchedule(t, new ElementId(BuiltInCategory.OST_GenericModel)); vs.Name = nm;
                    addFields(vs, new[] { "Family and Type", "EC_BuildingId", "EC_Confidence" });
                }
                tx.Commit();
            }
            seedSchedules.Add(nm);
        } catch (Exception ex) { warnings.Add("seed schedule " + nm + ": " + ex.GetType().Name + " " + ex.Message.Split('\n')[0]); }
    }
    foreach (var n in seedSchedules.Concat(schedules)) {
        var vs = new FilteredElementCollector(t).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().First(x => x.Name == n);
        // look for a documented switch by name; the API has none today, so this stays "unknown (hand step)"
        var pi = vs.Definition.GetType().GetProperties().FirstOrDefault(p => p.Name.IndexOf("Blank", StringComparison.OrdinalIgnoreCase) >= 0);
        if (pi != null) { try { pi.SetValue(vs.Definition, false); blankRow[n] = "off"; } catch { blankRow[n] = "unknown"; } }
        else blankRow[n] = A("blank_row_off") == "true" ? "off (by schedule_ui.py)" : "unknown";
    }
    if (blankRow.Values.Any(v => v == "unknown")) handSteps.Add("hand step: turn off 'Blank row before data' on the seed schedules (revit/schedule_ui.py, or Schedule Properties > Appearance), then save the .rte; rerun with args.blank_row_off=true to record it");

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
bool good = viewTemplates.Count == 12 && schedules.Count == 2 && bound.Count >= 26 && wallTypes.Count == 1 && roofTypes.Count == 2 && floorTypes.Count == 1
    && filters.Count == 10 && seedSchedules.Count == 2 && viewportTypes.Contains("EC-NoTitle") && subcatColors.Count > 0 && subcatColors.Values.All(v => v == "0,0,0");
return new { ok = good, viewport_types = viewportTypes, subcat_colors = subcatColors, bound = bound.Count, refused, key_params = keyParams.Count, view_templates = viewTemplates, schedules, text_type = textType, phases, legends,
    wall_types = wallTypes, roof_types = roofTypes, floor_types = floorTypes, families, filters, graphics, seed_schedules = seedSchedules, blank_row = blankRow, hand_steps = handSteps,
    warnings, sizeKB = new FileInfo(rte).Length / 1024 };
class EcFamilyOpts : IFamilyLoadOptions {
    public bool OnFamilyFound(bool inUse, out bool overwriteParameterValues) { overwriteParameterValues = true; return true; }
    public bool OnSharedFamilyFound(Family sharedFamily, bool inUse, out FamilySource source, out bool overwriteParameterValues) { source = FamilySource.Family; overwriteParameterValues = true; return true; }
}
