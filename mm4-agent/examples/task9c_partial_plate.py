"""Task 9, request 3: "Add 50 uL of buffer to A1-D6 only."

Chosen output: a worklist (VI string) with 0 for every well outside the
range. Native pipetting moves whole columns, so a partial plate cannot be
said natively -- the gap left open in task 6, where 20 samples moved 24 wells.

Built by copying the method task 5 proved and changing only the destination
and the marker. Writing the Aspirate step from scratch failed: MM4 REFUSES TO
LOAD a method whose step carries a parameter name it does not know
(plateName, liquidClassName and airGapVolume were all invented; the real ones
are plate, height, motionProfileName, flowrateOrPressure and 96 per-well
blocks). The failure shows only in MM4's Output pane as
"Failed to load Method '...'", not in the workspace log.
"""
import sys, os, json
sys.path.insert(0, r"C:\dev\Website\mm4-agent\tools")
from met import Method, Step, TYPE_STRING, TYPE_BOOL
import vistring

WS      = r"C:\MethodManager4\Workspaces\LO5042\Methods"
LOGIC   = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
COMMENT = "b373a8f8-2f99-4c10-aece-1b9a9273f5f1"
MARKER  = "AGENT TASK9C MARKER 7fe104"

WANTED = {f"{row}{col:02d}": 50.0 for row in "ABCD" for col in range(1, 7)}
volumes = {well: WANTED.get(well, 0.0) for well in vistring.WELLS_96}
assert sum(1 for v in volumes.values() if v) == 24

vi = vistring.vi_string(volumes, airgap_or_blowout=10, trailing_airgap=5)
open("task9c_vi.txt", "w").write(vi)
json.dump(WANTED, open("task9c_expected.json", "w"))
print("VI: %d wells at 50 uL, %d at zero" %
      (len(WANTED), 96 - len(WANTED)))

m = Method.read(os.path.join(WS, "AGENT Task5 Normalization.met"))
m.steps[0] = Step("Comment", COMMENT, LOGIC,
                  {"Comment": (TYPE_STRING, MARKER), "OutputLog": (TYPE_BOOL, "True")})
m.properties["Description"] = "Task 9c: 50 uL to A1-D6 only, zeros elsewhere."
print("settle:", m.settle())
name = sys.argv[1] if len(sys.argv) > 1 else "AGENT Task9c Partial Plate.met"
m.write(os.path.join(WS, name))
print("wrote", name, "(%d steps)" % len(m.steps))
