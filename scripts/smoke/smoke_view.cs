// smoke_view.cs -- smoke harness helper: put one floor plan view on sheet args.sheet (default A-201), centred.
// Reuses an existing non-template floor plan that is not on a sheet yet, else creates one on the first level.
// Idempotent: a sheet that already has a viewport is left alone. Runs in exec's transaction on the active document.
string num = args != null && args.ContainsKey("sheet") ? args["sheet"].ToString() : "A-201";
var sheet = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>().FirstOrDefault(s => s.SheetNumber == num);
if (sheet == null) return new { ok = false, error = "no sheet " + num };
if (sheet.GetAllViewports().Count > 0) return new { ok = true, note = "sheet already has a viewport", viewports = sheet.GetAllViewports().Count };
var onSheet = new HashSet<long>(new FilteredElementCollector(doc).OfClass(typeof(Viewport)).Cast<Viewport>().Select(v => v.ViewId.Value));
var view = new FilteredElementCollector(doc).OfClass(typeof(ViewPlan)).Cast<ViewPlan>()
    .FirstOrDefault(v => !v.IsTemplate && v.ViewType == ViewType.FloorPlan && !onSheet.Contains(v.Id.Value));
bool created = false;
if (view == null) {
    var lvl = new FilteredElementCollector(doc).OfClass(typeof(Level)).FirstElementId();
    var vft = new FilteredElementCollector(doc).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(x => x.ViewFamily == ViewFamily.FloorPlan);
    view = ViewPlan.Create(doc, vft.Id, lvl); created = true;
}
var tpl = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().FirstOrDefault(v => v.IsTemplate && v.Name == "EC-Plan 1/4");
if (tpl != null) view.ViewTemplateId = tpl.Id;
view.Name = "Smoke plan";
// an empty plan has no extent and Viewport.Create returns null: crop it to a 40 x 24 ft window (10 x 6 in at 1/4")
var cb = view.CropBox;
view.CropBoxActive = true;
view.CropBox = new BoundingBoxXYZ { Transform = cb.Transform, Min = new XYZ(-20, -12, cb.Min.Z), Max = new XYZ(20, 12, cb.Max.Z) };
view.CropBoxVisible = false;
// sheet centre from the title block's outline (the frame is 17 x 11 in; the viewport goes in the left of the drawing area)
var vp = Viewport.Create(doc, sheet.Id, view.Id, new XYZ(0.4, 0.35, 0));   // lands centred about (0.6, 0.47) ft: left of the strip
if (vp == null) return new { ok = false, error = "Viewport.Create returned null", view = view.Name, canAdd = Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id) };
return new { ok = true, view = view.Name, created, template = tpl != null ? tpl.Name : "", viewport = vp.Id.Value, viewports = sheet.GetAllViewports().Count };
