// schedule_open.cs -- make a schedule the active view (for revit/schedule_ui.py), in the document that is open in the UI.
//   bim revit exec --instance <id> --no-transaction --file revit/schedule_open.cs --args-json '{"name":"EC Seed Schedule"}'
// Reply: {ok, requested}. The view switch is asynchronous: wait ~1 s before driving the UI.
var d = uiApp.ActiveUIDocument;
if (d == null) return new { ok = false, error = "no document open in the UI" };
var v = new FilteredElementCollector(d.Document).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().FirstOrDefault(x => x.Name == args["name"].ToString());
if (v == null) return new { ok = false, error = "no schedule named " + args["name"] };
d.RequestViewChange(v);
return new { ok = true, requested = v.Name };
