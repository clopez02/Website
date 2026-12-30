"""Task 7: tasks 4 and 5 become submethods, each still runnable alone.

Run Sub takes a Filename *relative to the Methods folder*, which is why
every call in this workspace reads "Submethods\\Something.met".

Two options matter and both are copied from real calls here:

  InheritWorktable   True in all but one of the 185 calls in LO5042.
  WaitForExecution   False in most of them -- Run Sub is asynchronous by
                     default, and StatusVariable is how the parent follows
                     a child it did not wait for. That is the mechanism
                     behind Cyrus's four-plate design, and behind the
                     VaccMet1..4 = Finished values still sitting in
                     WorkspaceVariables.config from a run in July.

This parent waits for each child, because both children drive the same
VVP96 and running them at once would be a device conflict. It still sets
a StatusVariable for each, so the status can be read back afterwards.
"""
import sys, os, shutil
sys.path.insert(0, r"C:\dev\Website\mm4-agent\tools")
from met import Method, Step, METHOD_DEFAULTS, TYPE_STRING, TYPE_BOOL, TYPE_DOUBLE, TYPE_INT
from worktable import Workspace, Placement

WS      = r"C:\MethodManager4\Workspaces\LO5042"
LOGIC   = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
COMMENT = "b373a8f8-2f99-4c10-aece-1b9a9273f5f1"
RUNSUB  = "4a90f3a3-434f-492a-84b6-c7ef0d34b1e4"
SUBDIR  = os.path.join(WS, "Methods", "Submethods")
MARKER  = "AGENT TASK7 MARKER 6b29fe"


def comment(text):
    return Step("Comment", COMMENT, LOGIC,
                {"Comment": (TYPE_STRING, text), "OutputLog": (TYPE_BOOL, "True")})


def run_sub(filename, status, wait=True):
    return Step("Run Sub", RUNSUB, LOGIC, {
        "Filename": (TYPE_STRING, filename),
        "FilenameVariable": (TYPE_STRING, ""),
        "InheritWorktable": (TYPE_BOOL, "True"),
        "MethodLabel": (TYPE_STRING, ""),
        "StatusVariable": (TYPE_STRING, status),
        "WaitForExecution": (TYPE_BOOL, "True" if wait else "False")})


# --- the two children, made from the methods tasks 4 and 5 already proved ---
def child(source, name, marker):
    """Copy a proved method, give it its own marker, keep it runnable alone."""
    m = Method.read(os.path.join(WS, "Methods", source))
    m.steps[0] = comment(marker)          # its own marker, so the log tells them apart
    m.properties["UserPermission"] = "True"
    m.properties["Description"] = f"Submethod, and runnable on its own: {name}"
    m.settle()
    m.write(os.path.join(SUBDIR, name + ".met"))
    return len(m.steps)


n1 = child("AGENT Task4 Twelve Columns.met", "AGENT Sub Columns", "AGENT SUB COLUMNS 6b29fe")
n2 = child("AGENT Task5 Normalization.met",  "AGENT Sub Normalize", "AGENT SUB NORMALIZE 6b29fe")
print("wrote Submethods\\AGENT Sub Columns.met    (%d steps)" % n1)
print("wrote Submethods\\AGENT Sub Normalize.met  (%d steps)" % n2)

# --- the parent -----------------------------------------------------------
parent = Method(steps=[
    comment(MARKER),
    comment("Calling the twelve-column submethod."),
    run_sub(r"Submethods\AGENT Sub Columns.met", "AgentStatusColumns"),
    comment("Calling the normalization submethod."),
    run_sub(r"Submethods\AGENT Sub Normalize.met", "AgentStatusNormalize"),
    comment("Both submethods finished."),
], properties=dict(METHOD_DEFAULTS))
parent.properties["UserPermission"] = "True"
parent.properties["Description"] = "Task 7: one parent calling two submethods."
# InheritWorktable True means the child uses the PARENT's worktable, not its
# own -- the opposite of what the name suggests from the child's side. With no
# map here the first child failed with "Can not locate a top-most plate with
# either the name or bar code 'Source_Res'". So the parent owns the deck, and
# it has to be the union of what every child names. That is also why 184 of
# the 185 real Run Sub calls in LO5042 pass True: the parent is the one place
# the deck is described.
ws = Workspace(WS)
parent.worktable_maps = [ws.resource_map([
    Placement("Loc_01", "Source_Res",   "Reservoir"),
    Placement("Loc_02", "Dest_Plate",   "96 Well Plate"),
    Placement("Loc_03", "Tips_01",      "Teach96_DDX"),
    Placement("Loc_04", "Source_Plate", "96 Well Plate", barcode="LJ40003456"),
])]
print("settle:", parent.settle())
parent.write(os.path.join(WS, "Methods", "AGENT Task7 Parent v2.met"))
print("wrote AGENT Task7 Parent v2.met (%d steps)" % len(parent.steps))
