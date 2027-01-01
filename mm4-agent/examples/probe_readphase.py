"""The read phase on its own, with no protocol phase in front of it.

Every ingredient passes in isolation -- all four shapes of Move Plate,
every destination, the fixed-index ListParser, and the variables hold
exactly 'Loc_38' and 'Loc_50' when the driver stops on the error. So
the question left is whether the 94 steps of pipetting before it are
what makes the difference. This method is the read phase and nothing
else; if it passes, they are.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import commands as C          # noqa: E402
import task11_driver as D     # noqa: E402
from met import Method        # noqa: E402

METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")
DECK = r"C:\MethodManager4\Workspaces\LO5042\Scripts\deck-big.txt"


def main() -> int:
    template = Method.read(str(METHODS / D.WORKTABLE_FROM))
    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    before = []
    if "--with-sub" in sys.argv:
        # One concurrent submethod, exactly as the protocol phase runs
        # them. The most structurally suspicious thing the protocol
        # phase does to the worktable: a sub started with
        # InheritWorktable carries its own copy of the map.
        before = [C.comment("PROBE one concurrent vacuum sub first"),
                  C.assign("Idle", "VacStatus0"),
                  C.run_sub(filename=D.SUBMETHODS
                            + r"\AGENT Standard_Vac0.met", wait=False),
                  C.wait_for_variable("VacStatus0", "Idle", timeout=60)]
    if "--with-tips" in sys.argv:
        # The other candidate: the head picking tips up and putting
        # them back.
        before = [C.comment("PROBE load and eject tips first"),
                  C.assign("TipsBuff_01", "Probe_Tips"),
                  C.load_tips("Probe_Tips"),
                  C.eject_tips("Probe_Tips")]
    m.steps = ([C.comment("PROBE read phase alone"),
                C.assign(DECK, "Cur_ProtocolFile")] + before
               + D.read_phase(tag=""))
    for s in m.steps:
        s.ensure_vid()
    name = "AGENT Probe ReadPhase.met"
    m.write(str(METHODS / name))
    print(name, len(m.steps), "steps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
