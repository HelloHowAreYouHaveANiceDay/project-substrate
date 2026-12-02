// inventory.cs -- what a project made from the ec-model template carries (the 1.1.0 inventory). Read-only.
//   bim revit exec --instance <id> --file scripts/smoke/inventory.cs
// Reply: {ok, wall_types, roof_types, floor_types, families, filters, schedules, view_templates, params, phases, levels, counts,
//   viewport_types, subcat_colors}
if (doc == null) return new { ok = false, error = "no active document" };
List<string> Names<T>() where T : Element => new FilteredElementCollector(doc).OfClass(typeof(T)).Cast<T>().Select(x => x.Name).OrderBy(x => x).ToList();
var ec = (IEnumerable<string> l) => l.Where(n => n.StartsWith("EC") || n.StartsWith("ec")).ToList();
var pb = new List<string>();
var it = doc.ParameterBindings.ForwardIterator();
while (it.MoveNext()) { var n = it.Key.Name; if (n.StartsWith("EC")) pb.Add(n); }
pb.Sort();
var subcat = new Dictionary<string, string>();
foreach (var bc0 in new[] { BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows }) {
    var parent = Category.GetCategory(doc, bc0);
    if (parent == null) continue;
    foreach (Category sc in parent.SubCategories) subcat[parent.Name + "/" + sc.Name] = sc.LineColor.Red + "," + sc.LineColor.Green + "," + sc.LineColor.Blue;
}
var counts = new Dictionary<string, int>();
foreach (var bc in new[] { BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Roofs, BuiltInCategory.OST_Rooms })
    counts[bc.ToString().Replace("OST_", "")] = new FilteredElementCollector(doc).OfCategory(bc).WhereElementIsNotElementType().GetElementCount();
return new {
    ok = true,
    wall_types = ec(Names<WallType>()), roof_types = ec(Names<RoofType>()), floor_types = ec(Names<FloorType>()),
    families = ec(Names<Family>()), filters = ec(Names<ParameterFilterElement>()),
    schedules = new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().Where(v => !v.IsTemplate && v.Name.StartsWith("EC")).Select(v => v.Name).OrderBy(x => x).ToList(),
    view_templates = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Where(v => v.IsTemplate && v.Name.StartsWith("EC")).Select(v => v.Name).OrderBy(x => x).ToList(),
    params_bound = pb, phases = Names<Phase>(), levels = Names<Level>(), counts,
    viewport_types = new FilteredElementCollector(doc).OfClass(typeof(ElementType)).Cast<ElementType>().Where(x => x.FamilyName == "Viewport").Select(x => x.Name).OrderBy(x => x).ToList(),
    subcat_colors = subcat
};
