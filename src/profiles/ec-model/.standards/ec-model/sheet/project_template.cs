// Sheet template: author the project template (.rte) that carries the title block, OR load the title block and the
// text types into the active project (TP-2).
//
//   author a template (no document needed; run titleblock.cs first):
//   bim revit exec --instance <id> --allow-no-doc --no-transaction --file project_template.cs \
//       --args-json '{"layout":"<layout.json>","out":"<out dir>","year":"2026"}'
//
//   load into the active project (a fresh project from any template):
//   bim revit exec --instance <id> --file project_template.cs \
//       --args-json '{"layout":"<layout.json>","out":"<out dir>","load":true}'
//
// Author mode: the base is a `<None>` project (app.NewProjectDocument, no template file, so nothing from an Autodesk
// template is redistributed: SUBSTRATE P2) saved as a .rte. args.base="<some.rte>" starts from a template file instead
// (never for a release build). The base is stripped of sheets and views, purged, then (AFTER the purge, or the purge deletes it again) the title block family and the text types
// from layout.styles are loaded. Load mode does the last step on the active document only.
// Text types are named <layout.text_prefix><style> (default "ec-").
using System.IO;
using System.Text.Json;

Func<string, string> A = k => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string layoutPath = A("layout"), outDir = A("out");
if (layoutPath == "" || outDir == "") return new { ok = false, error = "args.layout and args.out are required" };
bool load = A("load").ToLower() == "true";
var L = JsonDocument.Parse(File.ReadAllText(layoutPath)).RootElement;
string family = L.GetProperty("family").GetString();
string prefix = L.TryGetProperty("text_prefix", out var tp) ? tp.GetString() : "ec-";
string tbRfa = Path.Combine(outDir, family + ".rfa");
string outRte = Path.Combine(outDir, family + ".rte");
string year = A("year") == "" ? "2026" : A("year");
string baseRte = A("base");   // "" = the <None> base: no Autodesk template file is used (SUBSTRATE P2)
if (!File.Exists(tbRfa)) return new { ok = false, stage = "titleblock-missing", tbRfa };
if (!load && baseRte != "" && !File.Exists(baseRte)) return new { ok = false, stage = "base", baseRte };
Func<double, double> FT = i => i / 12.0;

// Load the family and create or refresh one text type per layout style, in document d. Call inside a transaction.
Func<Document, List<string>> loadInto = d => {
    Family fam;
    d.LoadFamily(tbRfa, out fam);   // null when already loaded: look it up by name regardless
    fam = new FilteredElementCollector(d).OfClass(typeof(Family)).Cast<Family>().FirstOrDefault(x => x.Name == family);
    var made = new List<string>();
    var baseType = new FilteredElementCollector(d).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().First();
    foreach (var p in L.GetProperty("styles").EnumerateObject()) {
        var s = p.Value; string tn = prefix + p.Name;
        var nt = new FilteredElementCollector(d).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().FirstOrDefault(x => x.Name == tn)
                 ?? baseType.Duplicate(tn) as TextNoteType;
        nt.get_Parameter(BuiltInParameter.TEXT_FONT).Set(s.GetProperty("font").GetString());
        nt.get_Parameter(BuiltInParameter.TEXT_SIZE).Set(FT(s.GetProperty("pt").GetDouble() * s.GetProperty("cap").GetDouble() / 72.0));
        nt.get_Parameter(BuiltInParameter.TEXT_STYLE_BOLD).Set(s.GetProperty("bold").GetBoolean() ? 1 : 0);
        var c = s.GetProperty("rgb");
        nt.get_Parameter(BuiltInParameter.LINE_COLOR).Set(c[0].GetInt32() + c[1].GetInt32() * 256 + c[2].GetInt32() * 65536);
        try { nt.get_Parameter(BuiltInParameter.TEXT_BACKGROUND).Set(1); } catch { }
        made.Add(tn);
    }
    made.Insert(0, fam != null ? fam.Name : "");
    return made;
};

if (load) {
    if (doc == null) return new { ok = false, error = "load mode needs an active document" };
    var got = loadInto(doc);   // exec's own transaction wraps this
    return new { ok = got[0] != "", mode = "load", titleBlock = got[0], styles = got.Skip(1).ToList() };
}

Document t = null;
string err = null;
string tbLoaded = null;
int sheetsDeleted = 0, viewsDeleted = 0, purged = 0;
var styles = new List<string>();
try {
    t = baseRte == "" ? app.NewProjectDocument(UnitSystem.Imperial) : app.NewProjectTemplateDocument(baseRte);
    using (var tx = new Transaction(t, "Strip to the sheet template")) {
        tx.Start();
        foreach (var s in new FilteredElementCollector(t).OfClass(typeof(ViewSheet)).ToElementIds().ToList()) {
            try { t.Delete(s); sheetsDeleted++; } catch { }
        }
        // keep one plan (Revit refuses to delete the last view; scripts create the views they need)
        var views = new FilteredElementCollector(t).OfClass(typeof(View)).Cast<View>()
            .Where(v => !v.IsTemplate && v.ViewType != ViewType.ProjectBrowser && v.ViewType != ViewType.SystemBrowser)
            .OrderBy(v => v.ViewType == ViewType.FloorPlan ? 1 : 0).ToList();
        for (int i = 0; i < views.Count - 1; i++) { try { t.Delete(views[i].Id); viewsDeleted++; } catch { } }
        tx.Commit();
    }
    for (int pass = 0; pass < 3; pass++) {
        ICollection<ElementId> unused = null;
        try { unused = t.GetUnusedElements(new HashSet<ElementId>()); } catch { }
        if (unused == null || unused.Count == 0) break;
        using (var tx = new Transaction(t, "Purge unused " + pass)) {
            tx.Start();
            foreach (var id in unused) {
                try {
                    var ue = t.GetElement(id);
                    if (ue == null) continue;
                    // the viewport types (Section 1 ...) are unused until a sheet exists, but template.cs derives EC-NoTitle from one
                    if (ue is ElementType uet && uet.FamilyName == "Viewport") continue;
                    t.Delete(id); purged++;
                } catch { }
            }
            tx.Commit();
        }
    }
    using (var tx = new Transaction(t, "Load title block + text types")) {
        tx.Start();
        var got = loadInto(t);
        tbLoaded = got[0] != "" ? got[0] : null;
        styles = got.Skip(1).ToList();
        tx.Commit();
    }
    t.SaveAs(outRte, new SaveAsOptions { OverwriteExistingFile = true, Compact = true });
    t.Close(false);
} catch (Exception ex) {
    err = ex.GetType().Name + ": " + ex.Message;
    try { if (t != null) t.Close(false); } catch { }
}
if (err != null) return new { ok = false, stage = "author", error = err };
if (tbLoaded == null) return new { ok = false, stage = "titleblock-not-loaded", template = outRte };
return new { ok = true, mode = "author", baseUsed = baseRte == "" ? "<None>" : baseRte, template = outRte, titleBlock = tbLoaded, styles, sheetsDeleted, viewsDeleted, purged,
             sizeKB = new FileInfo(outRte).Length / 1024 };
