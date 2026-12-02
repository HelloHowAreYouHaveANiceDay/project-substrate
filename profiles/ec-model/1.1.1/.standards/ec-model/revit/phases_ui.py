"""Drive Revit's Phasing dialog (the API cannot create phases).

  uv run --no-project --with pywinauto --with pillow python phases_ui.py <revit pid> [Existing Remodel Proposed]

Prerequisite: the Phasing dialog is open (exec: uiApp.PostCommand(PostableCommand.Phases)) in the document that should
carry the phases, which starts with the stock two (Existing, New Construction). The first name renames row 1, the last
renames the last row, and any names between are inserted after row 1 (rows 2..n-1). Ends with OK. Exit 0 when the
final grid was clicked through; the caller verifies the phase list with an exec (the grid is a custom control, so
there is no readback here). Row geometry (pixels from the dialog's top-left): row 1 name cell y=128, step 24, x=120.
"""
import sys
import time
from pywinauto import Desktop, mouse, keyboard

pid = int(sys.argv[1])

if len(sys.argv) > 2 and sys.argv[2] == "--legend":
    # Seed legend (ST-4): the API cannot create the first legend view. Prerequisite: the New Legend View dialog is open
    # (exec: uiApp.PostCommand(RevitCommandId.LookupPostableCommandId(PostableCommand.Legend))). Usage: ... <pid> --legend <name>
    lname = sys.argv[3] if len(sys.argv) > 3 else "EC Legend"
    for w in Desktop(backend="uia").windows():
        if w.process_id() != pid:
            continue
        for c in w.descendants(control_type="Window"):
            if c.window_text() == "New Legend View":
                edits = {e.window_text(): e for e in c.descendants(control_type="Edit")}
                edits["Name:"].set_edit_text(lname)
                time.sleep(0.3)
                [b for b in c.descendants(control_type="Button") if b.window_text() == "OK"][0].click_input()
                print("legend created:", lname)
                sys.exit(0)
    sys.exit("New Legend View dialog is not open")

names = sys.argv[2:] or ["Existing", "Remodel", "Proposed"]
if len(names) < 2:
    sys.exit("need at least two phase names")


def find_dialog():
    for w in Desktop(backend="uia").windows():
        if w.process_id() != pid:
            continue
        for c in w.descendants(control_type="Window"):
            if c.window_text() == "Phasing":
                return c
    return None


dlg = find_dialog()
if dlg is None:
    sys.exit("Phasing dialog is not open")
r = dlg.rectangle()
X0, Y0 = r.left, r.top
ROW_Y, ROW_H, NAME_X = 128, 24, 120
buttons = {b.window_text(): b for b in dlg.descendants(control_type="Button")}


def cell(row):
    return (X0 + NAME_X, Y0 + ROW_Y + ROW_H * (row - 1))


def rename(row, text):
    x, y = cell(row)
    mouse.click(coords=(x, y))
    time.sleep(0.3)
    mouse.double_click(coords=(x, y))
    time.sleep(0.4)
    keyboard.send_keys("^a")
    keyboard.send_keys(text.replace(" ", "{SPACE}") + "{ENTER}", with_spaces=False)
    time.sleep(0.4)


def select(row):
    mouse.click(coords=cell(row))
    time.sleep(0.3)


n_rows = 2
rename(1, names[0])
for name in reversed(names[1:-1]):
    select(1)
    buttons["After"].click_input()
    time.sleep(0.5)
    n_rows += 1
    rename(2, name)
rename(n_rows, names[-1])
if len(sys.argv) > 0:
    time.sleep(0.3)
buttons["OK"].click_input()
print("phases set:", names)
