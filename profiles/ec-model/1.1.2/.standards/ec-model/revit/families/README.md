# Label families

`EC-BuildingTag.rfa` (multi-category tag: label `EC_BuildingId`, line break, `EC_UnitCount`) and `EC Viewport Title.rfa` (view
titles: label `View Name`, `View Scale`). The API cannot create labels, so they were authored once through the Revit UI:

1. `app.NewFamilyDocument` on the stock `Annotations\Multi-Category Tag.rft` / `View Title.rft`; the View Title template's
   instruction note and dummy line are deleted; save as the family names above; open the file in the UI.
2. Set `app.SharedParametersFilename` to `params/EC_SharedParams.txt`. `PostCommand(PostableCommand.Label)`, click in the
   drawing area: the Edit Label dialog opens.
3. Tag only: its parameters are added through the dialog, not the API (parameters added with `FamilyManager.AddParameter` are
   not listed): "Add..." (a new category parameter) > "Select..." > the Shared Parameters dialog > pick `EC_BuildingId`,
   OK, OK; again for `EC_UnitCount`. Then select both in the list and press "Add -->". For the view title the built-in
   `View Name` and `View Scale` are in the list.
4. Remove duplicate rows from the Label Parameters grid ("<-- Remove"), tick Break on the first tag row, OK, save.
5. `revit/template.cs` loads both with `args.families = <this folder>`.

The dialogs are normal Win32 dialogs: pywinauto's win32 backend finds them quickly (the UIA backend takes minutes on a loaded
Revit window). Do not run `bim revit exec --dismiss-stale-dialogs` while one of them is open: it dismisses the dialog.

`EC Viewport Title` starts from Autodesk's `View Title.rft`, and `EC-Door 3070` / `EC-Window 4030` start from `Door.rft` /
`Window.rft`: stock template content. See RULES.md (Template, base).
