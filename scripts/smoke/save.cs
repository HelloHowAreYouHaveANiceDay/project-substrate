// save.cs -- save the active document in place. Run with --no-transaction. Reply: {ok, saved}.
if (doc == null) return new { ok = false, error = "no active document" };
doc.Save();
return new { ok = true, saved = doc.PathName };
