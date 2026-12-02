// probe.cs -- small read/write probes for the kit smoke. Run with exec's default transaction. Reply: {ok, ...}.
//   {"mode":"count"}                              -> {total}: every non-type element in the document
//   {"mode":"addnote","sheet":"Z-999"}            -> adds one TextNote of a foreign "ec-smoke-foreign" type (not an ec-fill-* type)
//   {"mode":"notes","sheet":"Z-999"}              -> {notes:{<type name>:n}, foreign:n}
//   {"mode":"rooms"}                              -> {phases:{<phase name>:n}} for placed rooms (Area > 0)
//   {"mode":"keys","schedule":"EC Conflicts"}     -> {rows:[[cell,...],...]} body text of a key schedule
//   {"mode":"titletexts","family":"ec-Sheet-B"}   -> {texts:[...]} every text in the title block family (--no-transaction)
//   {"mode":"openings","prefix":"OP:T1:"}         -> {items:[{c,fam,x,y}]} the doors and windows openings_from_module.cs placed
if (doc == null) return new { ok = false, error = "no active document" };
string A(string k) => args != null && args.ContainsKey(k) && args[k] != null ? args[k].ToString() : "";
string mode = A("mode");
if (mode == "count") {
    return new { ok = true, total = new FilteredElementCollector(doc).WhereElementIsNotElementType().GetElementCount() };
}
if (mode == "addnote" || mode == "notes") {
    var sheet = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>().FirstOrDefault(v => v.SheetNumber == A("sheet"));
    if (sheet == null) return new { ok = false, error = "sheet not found: " + A("sheet") };
    if (mode == "addnote") {
        var fname = "ec-smoke-foreign";
        var t = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().FirstOrDefault(x => x.Name == fname);
        if (t == null) t = new FilteredElementCollector(doc).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().First().Duplicate(fname) as TextNoteType;
        TextNote.Create(doc, sheet.Id, new XYZ(0.2, 0.2, 0), 0.3, "foreign note (smoke)", new TextNoteOptions(t.Id));
        return new { ok = true };
    }
    var by = new SortedDictionary<string, int>();
    foreach (var n in new FilteredElementCollector(doc, sheet.Id).OfClass(typeof(TextNote)).Cast<TextNote>()) {
        var tn = (doc.GetElement(n.GetTypeId()) as ElementType).Name;
        by[tn] = by.ContainsKey(tn) ? by[tn] + 1 : 1;
    }
    return new { ok = true, notes = by, foreign = by.ContainsKey("ec-smoke-foreign") ? by["ec-smoke-foreign"] : 0 };
}
if (mode == "rooms") {
    var ph = new SortedDictionary<string, int>();
    foreach (var r in new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType().Cast<Autodesk.Revit.DB.Architecture.Room>().Where(r => r.Area > 0)) {
        var p = r.get_Parameter(BuiltInParameter.ROOM_PHASE);
        var nm = p == null ? "?" : p.AsValueString();
        ph[nm] = ph.ContainsKey(nm) ? ph[nm] + 1 : 1;
    }
    return new { ok = true, phases = ph };
}
if (mode == "keys") {
    var sch = new FilteredElementCollector(doc).OfClass(typeof(ViewSchedule)).Cast<ViewSchedule>().FirstOrDefault(v => !v.IsTemplate && v.Name == A("schedule"));
    if (sch == null) return new { ok = false, error = "schedule not found: " + A("schedule") };
    var body = sch.GetTableData().GetSectionData(SectionType.Body);
    var rows = new List<List<string>>();
    for (int i = 0; i < body.NumberOfRows; i++) {
        var row = new List<string>();
        for (int j = 0; j < body.NumberOfColumns; j++) row.Add(sch.GetCellText(SectionType.Body, i, j));
        rows.Add(row);
    }
    return new { ok = true, rows };
}
if (mode == "openings") {   // {"prefix":"OP:T1:"} -> {items:[{c, fam, x, y}]} doors and windows whose Comments start with the prefix
    var items = new List<object>();
    foreach (var e in new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
        .Concat(new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Windows).WhereElementIsNotElementType())) {
        var c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString() ?? "";
        if (!c.StartsWith(A("prefix"))) continue;
        var p = (e.Location as LocationPoint).Point;
        items.Add(new { c, fam = (e as FamilyInstance).Symbol.FamilyName, x = p.X, y = p.Y });
    }
    return new { ok = true, items };
}
if (mode == "titletexts") {   // run with --no-transaction: EditFamily needs no open transaction
    var sym = new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType().Cast<FamilySymbol>().FirstOrDefault(s => s.FamilyName == A("family"));
    if (sym == null) return new { ok = false, error = "title block family not in the document: " + A("family") };
    var fd = doc.EditFamily(sym.Family);
    try { return new { ok = true, texts = new FilteredElementCollector(fd).OfClass(typeof(TextNote)).Cast<TextNote>().Select(n => n.Text.Trim()).ToList() }; }
    finally { fd.Close(false); }
}
return new { ok = false, error = "unknown mode: " + mode };
