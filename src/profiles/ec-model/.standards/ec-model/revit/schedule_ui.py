"""Turn off "Blank row before data" on the ACTIVE schedule view (the API has no switch for it).

  uv run --no-project --with pywinauto python schedule_ui.py <revit pid> [--on | --check]

Prerequisites: the schedule is the active view (revit/schedule_open.cs does that) and the Properties palette is showing
(toggle it with the ribbon's Properties button; it stays docked between runs). The script clicks the palette's
"Appearance: Edit..." cell (the palette grid is custom-drawn, so the cell is found by its offset from the palette's
top-left: x 193, y 454 on a regular schedule, y 381 on a key schedule), selects the Appearance tab of the Schedule
Properties dialog, sets the "Blank row before data" checkbox and presses OK. Both the palette and the dialog are found with
the win32 backend (fast); the UIA backend takes minutes on a loaded Revit window.
Exit 0 and prints "blank row: off" when the checkbox read back as unchecked; exit 1 otherwise.
"""
import sys
import time
from pywinauto import Application, mouse

pid = int(sys.argv[1])
want_on = "--on" in sys.argv
check = "--check" in sys.argv   # read the state only: press Cancel, never toggle
PAL_DX, PAL_DYS = 193, (454, 381)
TITLE = r"(Schedule|Sheet List|Key Schedule|Material Takeoff) Properties"

app = Application(backend="win32").connect(process=pid)
main = app.window(title_re="Autodesk Revit.*Schedule:.*")
if not main.exists(timeout=10):
    sys.exit("the active view is not a schedule (run schedule_open.cs first)")


def dialog(wait):
    d = app.window(title_re=TITLE)
    return d if d.exists(timeout=wait) else None


d = dialog(0.5)
if d is None:
    pal = [c for c in main.wrapper_object().children() if c.class_name().startswith("Afx:ControlBar") and c.window_text() == "Properties" and c.is_visible()]
    if not pal:
        sys.exit("the Properties palette is not showing (click the ribbon's Properties button)")
    r = pal[0].rectangle()
    # a key schedule has one more row, so the Appearance cell sits higher: try each offset; any "Edit..." cell opens the same
    # dialog, and the Appearance tab is selected below
    for dy in PAL_DYS:
        mouse.click(coords=(r.left + PAL_DX, r.top + dy))
        d = dialog(3)
        if d is not None:
            break
if d is None:
    sys.exit("Schedule Properties did not open")
d.child_window(class_name="SysTabControl32").select("Appearance")
time.sleep(0.5)
box = d.child_window(title_re="Blan&?k row before data", class_name="Button")
if not box.exists(timeout=3):
    sys.exit("no 'Blank row before data' checkbox: the Appearance tab is not showing")
if not check and (box.get_check_state() == 1) != want_on:
    box.click()
    time.sleep(0.3)
state = box.get_check_state()
d.child_window(title_re="&?Cancel" if check else "&?OK", class_name="Button").click()
time.sleep(0.8)
print("blank row:", "on" if state == 1 else "off")
sys.exit(0 if check or (state == 1) == want_on else 1)
