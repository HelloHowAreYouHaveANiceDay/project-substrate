// smoke_view.cs -- make a placeable smoke view: a drafting view holding one detail line, so sheet and viewport scripts
// (fill_sheet.cs scale:auto, viewport placement) can be exercised without any model content.
//
//   bim revit exec --instance <id> --file kit/smoke_view.cs --args-json '{"name":"EC Smoke","scale":96}'
//
// Idempotent: a drafting view with that name is reused (its lines are kept). Returns the view id and its scale.
if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string name = A("name") == "" ? "EC Smoke" : A("name");
int scale = A("scale") == "" ? 96 : int.Parse(A("scale"));
var view = new FilteredElementCollector(doc).OfClass(typeof(ViewDrafting)).Cast<ViewDrafting>().FirstOrDefault(v => v.Name == name);
bool created = false;
if (view == null) {
    var vft = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().FirstOrDefault(t => t.ViewFamily == ViewFamily.Drafting);
    if (vft == null) return new { ok = false, error = "no drafting view type" };
    view = ViewDrafting.Create(doc, vft.Id);
    view.Name = name;
    view.Scale = scale;
    doc.Create.NewDetailCurve(view, Line.CreateBound(new XYZ(0, 0, 0), new XYZ(5, 0, 0)));
    created = true;
}
return new { ok = true, id = view.Id.ToString(), name = view.Name, scale = view.Scale, created };
