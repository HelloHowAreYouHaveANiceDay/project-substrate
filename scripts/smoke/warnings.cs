// warnings.cs -- the document's Revit warnings (read-only). Reply: {ok, count, warnings}.
if (doc == null) return new { ok = false, error = "no active document" };
var w = doc.GetWarnings().Select(x => x.GetSeverity() + ": " + x.GetDescriptionText()).ToList();
return new { ok = true, count = w.Count, warnings = w };
