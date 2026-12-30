"""Task 11: slot-based parallelisation, built to Cyrus's template.

His ``Train_Agent_Concurrent_Await`` is the shape; this emits that shape
from a protocol file instead of having it typed in. What the generator
supplies that the template hard-codes:

    maxSteps          the longest active protocol's step count
    Cur_ActiveSlots   how many slots actually hold a plate
    Cur_Reagents      per step k, across the slots, & where a slot is done
    Cur_VacProfs      likewise
    Cur_Cycles        likewise
    Cur_CyclesMax     the most cycles any slot wants at this step

Cyrus, on maxSteps: *"it was an example for your task, you should be
emitting that value as the longest active protocol step count"*. So his
template is not patched; this computes it.

Four nested structures, outermost first:

    k    step of the protocol        1 .. maxSteps
    c    cycle within the step       1 .. Cur_CyclesMax
    p    slot                        0 .. Cur_ActiveSlots
         skip if this slot is done, else wait for its vacuum and run it
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import commands as C
import protocol as P
from met import Method

SUBMETHODS = r"C:\MethodManager4\Workspaces\LO5042\Methods\Submethods"
METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")

IDLE, ACTIVE = "Idle", "Active"


def status_variable(slot: int) -> str:
    return f"VacStatus{slot}"


def build_submethod(vacuum: str, slot: int, template: Method,
                    tag: str) -> tuple[str, Method]:
    """One slot's vacuum: Active on entry, the wait, Idle on exit.

    Cyrus: *"each sub method starts with 'active' and completing returns
    'idle'"*. The Idle must be the last step and must always be reached,
    or the driver waits forever on a slot that has already finished.
    """
    name = P.submethod_for(vacuum, slot)
    seconds = P.seconds_for(vacuum, simulated=True)
    m = Method()
    m.properties = dict(template.properties)
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    m.steps = [
        C.comment(f"{name}: {P.seconds_for(vacuum)}s on the instrument, "
                  f"{seconds}s simulated"),
        C.assign(ACTIVE, status_variable(slot)),
        C.run_sub(filename=str(Path(SUBMETHODS) / f"AGENT Vac Wait{tag}.met")),
        C.assign(IDLE, status_variable(slot)),
    ]
    for s in m.steps:
        s.ensure_vid()
    return f"AGENT {name}{tag}.met", m


def build_driver(batch: list[P.Protocol | None], template: Method,
                 tag: str, concurrent: bool = True) -> Method:
    slots = len(batch)
    m = Method()
    m.properties = dict(template.properties)
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    steps = [
        C.comment("AGENT Task11 driver. Slots run their own protocols; "
                  "one slot's vacuum must not hold up another."),
        # Cyrus's init: never run stale. Every variable the loops read is
        # written here first, so a value left by a previous run cannot be
        # mistaken for this run's.
        C.assign(str(P.longest(batch)), "maxSteps"),
        C.assign(str(sum(1 for b in batch if b)), "Cur_ActiveSlots"),
    ]
    for slot in range(slots):
        steps.append(C.assign(IDLE, status_variable(slot)))

    steps.append(C.begin_loop("k"))
    # One emitted list per field, rebuilt at each step of the protocol.
    for k in range(1, P.longest(batch) + 1):
        steps.append(C.if_("k", str(k - 1)))
        steps.append(C.assign(P.reagents_for(batch, k), "Cur_Reagents"))
        steps.append(C.assign(P.vacuum_profiles_for(batch, k), "Cur_VacProfs"))
        steps.append(C.assign(P.cycles_for(batch, k), "Cur_Cycles"))
        steps.append(C.assign(str(P.max_cycles(batch, k)), "Cur_CyclesMax"))
        steps.append(C.end_if())

    steps.append(C.begin_loop("c"))
    steps.append(C.begin_loop("p"))
    steps += [
        C.list_parser("Cur_Reagents", "p", "Cur_Reagent"),
        C.list_parser("Cur_VacProfs", "p", "Cur_VacProf"),
        C.list_parser("Cur_Cycles", "p", "Cur_Cycle"),
        C.assign(P.TIPS_SOURCE_TEMPLATE, "TipSource"),
        C.assign(P.BUFFER_SOURCE_TEMPLATE, "BufferSource"),
        C.assign(f"{SUBMETHODS}\\AGENT #Cur_VacProf##p#{tag}.met",
                 "Cur_VacProfPath"),
    ]
    # Two different reasons to sit out, and they need separate tests.
    #
    # A slot with no step k at all emits & for every field, and & is not a
    # number -- comparing it to the cycle counter is not a comparison that
    # means anything, so it has to be caught first. The Python side gets
    # this for free because skip_slot checks for None before it looks at
    # cycles; the method has to spell it out.
    steps.append(C.if_("Cur_Cycle", P.SKIP, operator="Matches"))
    steps.append(C.comment("slot empty or its protocol is finished"))
    steps.append(C.else_())
    # A slot that has run out of cycles sits out while another catches up.
    steps.append(C.if_("c", operator=">=", value_variable="Cur_Cycle"))
    steps.append(C.comment("slot done at this step; another is still going"))
    steps.append(C.else_())
    steps.append(C.comment("aspirate and dispense this slot here"))

    # The variable's NAME cannot be interpolated, so one branch per slot.
    for slot in range(slots):
        steps.append(C.if_("p", str(slot)) if slot == 0
                     else C.else_if("p", str(slot)))
        steps.append(C.wait_for_variable(status_variable(slot), IDLE))
    steps.append(C.end_if())

    steps.append(C.run_sub(filename_variable="Cur_VacProfPath",
                           wait=not concurrent))
    steps.append(C.end_if())
    steps.append(C.end_if())

    steps.append(C.loop_until("p", "Cur_ActiveSlots"))
    steps.append(C.loop_until("c", "Cur_CyclesMax"))
    steps.append(C.loop_until("k", "maxSteps"))

    m.steps = steps
    for s in m.steps:
        s.ensure_vid()
    return m


def generate(names: list[str], tag: str = "", concurrent: bool = True):
    protocols = P.read(str(Path(__file__).with_name("protocols.txt")))
    batch = [protocols[n] for n in names]
    template = Method.read(str(METHODS / "AGENT Tips Clean 9f2d.met"))

    wanted = {(s.vacuum, i) for i, b in enumerate(batch) for s in b.steps}
    for vacuum, slot in sorted(wanted):
        filename, sub = build_submethod(vacuum, slot, template, tag)
        sub.write(str(METHODS / "Submethods" / filename))
        print("sub   ", filename)

    driver = build_driver(batch, template, tag, concurrent)
    name = f"AGENT Task11 Driver{tag}.met"
    driver.write(str(METHODS / name))
    print("driver", name, f"({len(driver.steps)} steps)")
    print("       maxSteps =", P.longest(batch),
          "| active slots =", sum(1 for b in batch if b),
          "| concurrent =", concurrent)
    return driver


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    generate(args[1:] or ["M1", "M2", "M3", "M4"],
             tag=f" {args[0]}" if args else "",
             concurrent="--serial" not in sys.argv)
