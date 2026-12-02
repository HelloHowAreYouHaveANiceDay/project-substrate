// Sheets: set the firm name in the title block family (replaces the static "FIRM NAME" text).
//
//   bim revit exec --instance <id> --no-transaction --file set_firm.cs --args-json '{"layout":"<layout.json>","firm":"Acme Design"}'
//
// MUST run with --no-transaction: Document.EditFamily and LoadFamily need no open transaction, and exec's default
// transaction makes them fail with "document is currently modifiable". (fill_sheet.cs refuses args.firm for that reason.)
// Run it once per project, before fill_sheet.cs. Idempotent: a family with no "FIRM NAME" text left returns firmSet=false, ok=true.
using System.IO;
using System.Text.Json;

Func<string, string> A = k => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string firm = A("firm"), layoutPath = A("layout");
if (firm == "" || layoutPath == "") return new { ok = false, error = "args.firm and args.layout are required" };
if (doc == null) return new { ok = false, error = "no active document" };
string family = JsonDocument.Parse(File.ReadAllText(layoutPath)).RootElement.GetProperty("family").GetString();
var sym = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType()
    .Cast<FamilySymbol>().FirstOrDefault(s => s.FamilyName == family);
if (sym == null) return new { ok = false, error = "titleblock-not-in-document" };
bool firmSet = false;
Document fd = null;
try {
    fd = doc.EditFamily(sym.Family);
    using (var ft = new Transaction(fd, "firm name")) {
        ft.Start();
        foreach (var tn in new FilteredElementCollector(fd).OfClass(typeof(TextNote)).Cast<TextNote>().Where(n => n.Text.Trim() == "FIRM NAME").ToList()) { tn.Text = firm; firmSet = true; }
        ft.Commit();
    }
    if (firmSet) fd.LoadFamily(doc, new FamilyLoadOptions());
} catch (Exception ex) { return new { ok = false, error = "firm-name-failed", detail = ex.Message }; }
finally { if (fd != null) fd.Close(false); }
return new { ok = true, firmSet, titleBlock = family };

class FamilyLoadOptions : IFamilyLoadOptions {
    public bool OnFamilyFound(bool familyInUse, out bool overwriteParameterValues) { overwriteParameterValues = true; return true; }
    public bool OnSharedFamilyFound(Family sharedFamily, bool familyInUse, out FamilySource source, out bool overwriteParameterValues) { source = FamilySource.Family; overwriteParameterValues = true; return true; }
}
