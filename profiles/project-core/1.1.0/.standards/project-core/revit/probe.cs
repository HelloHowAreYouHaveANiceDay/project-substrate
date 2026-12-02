// probe.cs -- READ-ONLY: where the title block sits on every sheet of the active model. Generalised from the
// proj-1501 gate (a15c864).
//
//   bim revit exec --instance <id> --no-transaction --file .standards/project-core/revit/probe.cs
//
// Reports, per sheet: the sheet outline, each title-block instance (family, type, location point, bbox on the
// sheet, bbox minus location = offset_min/offset_max), and every viewport's box center. Also lists EVERY title block
// family loaded in the model (title_block_families): that is the `title_block.replaces` list for standard.json (a list,
// the stock template ships several sizes). offset_min is the number to record in standard.json `origin_offsets_ft`
// for that layout: the probe is mandatory once per stock size, so a ChangeTypeId leaves the bbox per sheet unchanged.
using System.Text.Json;

if (doc == null) throw new InvalidOperationException("no active document");
double R(double v) => Math.Round(v, 6);
var sheets = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>()
    .Where(s => !s.IsPlaceholder).OrderBy(s => s.SheetNumber).ToList();
var outSheets = new List<object>();
foreach (var s in sheets)
{
    var tbs = new FilteredElementCollector(doc, s.Id).OfCategory(BuiltInCategory.OST_TitleBlocks)
        .WhereElementIsNotElementType().Cast<FamilyInstance>().ToList();
    var tbOut = tbs.Select(t =>
    {
        var lp = (t.Location as LocationPoint)?.Point;
        var bb = t.get_BoundingBox(s);
        return new
        {
            id = t.Id.Value,
            family = t.Symbol.FamilyName,
            type = t.Symbol.Name,
            type_id = t.GetTypeId().Value,
            location = lp == null ? null : new[] { R(lp.X), R(lp.Y), R(lp.Z) },
            bbox = bb == null ? null : new[] { R(bb.Min.X), R(bb.Min.Y), R(bb.Max.X), R(bb.Max.Y) },
            offset_min = (lp == null || bb == null) ? null : new[] { R(bb.Min.X - lp.X), R(bb.Min.Y - lp.Y) },
            offset_max = (lp == null || bb == null) ? null : new[] { R(bb.Max.X - lp.X), R(bb.Max.Y - lp.Y) },
        };
    }).ToList();
    var vps = s.GetAllViewports().Select(id => doc.GetElement(id) as Viewport).Where(v => v != null).Select(v =>
    {
        var c = v.GetBoxCenter();
        return new { id = v.Id.Value, view = doc.GetElement(v.ViewId).Name, center = new[] { R(c.X), R(c.Y) } };
    }).ToList();
    var ol = s.Outline;
    outSheets.Add(new
    {
        number = s.SheetNumber, name = s.Name, id = s.Id.Value,
        outline = new[] { R(ol.Min.U), R(ol.Min.V), R(ol.Max.U), R(ol.Max.V) },
        title_blocks = tbOut, viewports = vps,
    });
}
var families = new FilteredElementCollector(doc).OfClass(typeof(Family)).Cast<Family>()
    .Where(f => f.FamilyCategory != null && f.FamilyCategory.BuiltInCategory == BuiltInCategory.OST_TitleBlocks)
    .Select(f => new { name = f.Name, id = f.Id.Value, types = f.GetFamilySymbolIds().Select(i => doc.GetElement(i).Name).ToList() }).ToList();
return JsonSerializer.Serialize(new
{
    ok = true, path = doc.PathName, workshared = doc.IsWorkshared, detached = doc.IsDetached,
    title_block_families = families, sheets = outSheets,
});
