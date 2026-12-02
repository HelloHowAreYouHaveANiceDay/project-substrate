// Test harness: new project from the built template, saved and ACTIVATED, so fill_sheet.cs (which works on the active
// document) can run next.
//   bim revit exec --instance <id> --allow-no-doc --no-transaction --file new_project.cs \
//       --args-json '{"rte":"<out dir>/ec-Sheet-B.rte","rvt":"<out dir>/test.rvt"}'
using System.IO;
string rte = args["rte"].ToString(), rvt = args["rvt"].ToString();
var d = app.NewProjectDocument(rte);
d.SaveAs(rvt, new SaveAsOptions { OverwriteExistingFile = true });
d.Close(false);
var ud = uiApp.OpenAndActivateDocument(rvt);
return new { ok = true, rvt, active = ud.Document.Title };
