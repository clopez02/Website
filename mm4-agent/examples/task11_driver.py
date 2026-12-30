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

#: The script emits the lists; MM4 parses them. Cyrus's split.
SCRIPT = "AGENT_Protocol.cs"
#: Whose worktable to inherit. Cyrus: assume the RPC plates are
#: already loaded on the vac deck.
WORKTABLE_FROM = "NGS Multiple Column Types_GN.met"
SCRIPTS_DIR = r"C:\MethodManager4\Workspaces\LO5042\Scripts"
PROTOCOL_FILE = SCRIPTS_DIR + r"\AGENT_Protocols.txt"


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
    station = C.vacuum_station(slot)
    m = Method()
    m.properties = dict(template.properties)
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    m.steps = [
        C.comment(f"{name}: {station}, {P.seconds_for(vacuum)}s on the "
                  f"instrument, {seconds}s simulated"),
        # Each sub owns its own station name, as Cyrus asked. The slots
        # are 0-based and the stations 1-based, so slot 0 drives
        # VacStation1 -- an off-by-one here is a method that runs
        # perfectly and vacuums somebody else's plate.
        C.assign(station, "VacName"),
        C.assign(ACTIVE, status_variable(slot)),
        # Pump first, then the station: a station opened onto a pump that
        # is not running is not a vacuum.
        C.set_output(name=C.VACUUM_PUMP, active=True),
        C.set_output(name_variable="VacName", active=True),
        C.wait(seconds),
        C.set_output(name_variable="VacName", active=False),
        # The pump is deliberately NOT turned off here. Another slot may
        # still be vacuuming -- that is the whole point of the design --
        # and switching the pump off under it would end its vacuum
        # silently, with its own station still open and its status still
        # Active. The driver turns the pump off once, at the end.
        C.assign(IDLE, status_variable(slot)),
    ]
    for s in m.steps:
        s.ensure_vid()
    return f"AGENT {name}{tag}.met", m


def build_driver(batch: list[P.Protocol | None], template: Method,
                 tag: str, concurrent: bool = True,
                 names: tuple[str, ...] = (),
                 protocol_file: str = PROTOCOL_FILE) -> Method:
    slots = len(batch)
    names = names or tuple(b.name if b else P.SKIP for b in batch)
    m = Method()
    m.properties = dict(template.properties)
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    steps = [
        C.comment("AGENT Task11 driver. Slots run their own protocols; "
                  "one slot's vacuum must not hold up another."),
        # Recovery, not tip handling: a previous run that failed with
        # tips on leaves the simulated head holding them, and the next
        # Load Tips fails for a reason that has nothing to do with this
        # method. Costs nothing on the instrument.
        C.clear_tip_type(),
        # What the script needs to find its input. These three are the
        # only values baked into the method; everything else it derives,
        # so changing the batch does not mean regenerating the driver.
        C.assign(protocol_file, "Cur_ProtocolFile"),
        C.assign(P.SEPARATOR.join(names), "Cur_ProtocolNames"),
        # Cyrus's init: never run stale. maxSteps, Cur_ActiveSlots and
        # every VacStatus are written before anything reads them, so a
        # value left by a crashed run cannot be mistaken for this one's.
        # Two different things, and the run that confused them is why
        # both are here. LocsRPC are deck *locations*, which is what a
        # Move To Location wants. A Dispense wants the *plate* sitting
        # at that location -- give it a location and it reports "can not
        # locate a top-most plate", naming the location as though it
        # were a plate that is missing.
        C.assign("Loc_26+Loc_28+Loc_45+Loc_47", "LocsRPC"),
        # RPC_01 for slot 0: one-based again, like the vacuum stations.
        C.assign("+".join(f"RPC_{i + 1:02d}" for i in range(slots)),
                 "DestPlates"),
        # Never run stale: both tip variables are cleared here, so a
        # value left by a previous run cannot make the first pass think
        # it already has tips on.
        C.assign("", "temp_TipSource"),
        C.assign("no tips yet", "bool_TipsStart"),
        C.assign("init", "Cur_ProtocolMode"),
        C.run_script(SCRIPT),
    ]

    # The priority sweep, outermost. Priority reorders each protocol's
    # own steps -- a step at priority 2 runs before the ones at 0,
    # whatever order they were written in -- so it has to enclose k
    # rather than sit inside it. Everything below then indexes the steps
    # at the current priority, not the written step numbers.
    #
    # It counts UP. The sweep runs from the highest priority to the
    # lowest, but MM4 accepts a StepSize of -1 and does not honour it,
    # so a loop written max-to-min looks right and silently does the
    # wrong thing. The counter runs 0..PrioRange and the priority is
    # worked out by subtraction.
    steps.append(C.begin_loop("pr"))
    steps.append(C.expression("#PrioMax#-#pr#", "Cur_Prio"))
    steps.append(C.assign("prio", "Cur_ProtocolMode"))
    steps.append(C.run_script(SCRIPT))

    # A priority nobody uses still comes round, because the sweep covers
    # a contiguous range rather than the priorities that happen to be
    # used: a batch with steps at 3 and at 0 sweeps 3, 2, 1, 0, and two
    # of those have nothing in them. An MM4 loop is do-while, so an
    # empty priority has to be branched around rather than looped zero
    # times -- without this guard it runs one phantom step, which with
    # every slot skipped is a pass that pipettes nothing and is easy to
    # miss. Cyrus's own M1-M4 use 2, 1, 0 and -1, a full range with no
    # gap, so the guard is exercised by gap.txt instead.
    steps.append(C.if_("Cur_StepsAtPrio", "0", operator="Matches"))
    steps.append(C.comment("no steps at this priority; nothing to do"))
    steps.append(C.else_())

    steps.append(C.begin_loop("k"))
    # One script call per pass, in place of an If chain per step of the
    # protocol. It emits Cur_Reagents, Cur_VacProfs, Cur_Cycles and
    # Cur_CyclesMax for this k at this priority, and writes what it
    # emitted to the log -- which is the whole reason it is a script and
    # not thirty steps.
    steps.append(C.assign("step", "Cur_ProtocolMode"))
    steps.append(C.run_script(SCRIPT))

    steps.append(C.begin_loop("c"))
    steps.append(C.begin_loop("p"))
    steps += [
        C.list_parser("Cur_Reagents", "p", "Cur_Reagent"),
        C.list_parser("Cur_VacProfs", "p", "Cur_VacProf"),
        C.list_parser("Cur_Cycles", "p", "Cur_Cycle"),
        C.assign(P.TIPS_SOURCE_TEMPLATE, "TipSource"),
        C.assign(P.BUFFER_SOURCE_TEMPLATE, "BufferSource"),
        C.list_parser("LocsRPC", "p", "Cur_LocDest"),
        C.list_parser("DestPlates", "p", "Cur_DestPlate"),
        C.list_parser("Cur_Volumes", "p", "Cur_Volume"),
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
    # The real transfer. The script builds AspVI and DispVI now that the
    # slot's own volume has been parsed out of Cur_Volumes.
    steps.append(C.assign("vi", "Cur_ProtocolMode"))
    steps.append(C.run_script(SCRIPT))

    # Tips, following Cyrus's template. Same reagent as last time means
    # the same tips, so they are reused rather than thrown away: these
    # are buffer tips and the buffer has not changed. A different reagent
    # means eject first -- but only if something is loaded, which is what
    # bool_TipsStart is for. Ejecting with no tips is an error, and the
    # first pass of the first slot always has none.
    steps.append(C.if_("temp_TipSource", operator="Matches",
                       value_variable="TipSource"))
    steps.append(C.comment("same reagent as last time; keep the tips"))
    steps.append(C.else_())
    steps.append(C.if_("bool_TipsStart", "True", operator="Matches"))
    steps.append(C.eject_tips("temp_TipSource"))
    steps.append(C.end_if())
    steps.append(C.load_tips("TipSource"))
    steps.append(C.assign("True", "bool_TipsStart"))
    steps.append(C.end_if())

    steps.append(C.aspirate("BufferSource", vi_variable="AspVI"))
    steps.append(C.dispense("Cur_DestPlate", vi_variable="DispVI"))
    steps.append(C.assign("#TipSource#", "temp_TipSource"))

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
    # k now counts the steps at this priority, not the whole protocol.
    steps.append(C.loop_until("k", "Cur_StepsAtPrio"))
    steps.append(C.end_if())
    steps.append(C.loop_until("pr", "PrioRange"))

    # Leave the instrument initialised. Every slot has to be Idle before
    # the pump stops, or the last vacuum is cut short by the method
    # tidying up behind it.
    #
    # No If chain here, unlike inside the loop. There the branch picks
    # the one slot whose turn it is; here all four must be Idle, so the
    # waits are sequential. An If chain would wait for whichever slot p
    # happened to hold when the loop exited and leave the rest running
    # -- a method that passes every structural check and still stops the
    # pump mid-vacuum.
    for slot in range(slots):
        steps.append(C.wait_for_variable(status_variable(slot), IDLE))
    steps.append(C.set_output(name=C.VACUUM_PUMP, active=False))
    # Leave the instrument initialised: no tips on the head either.
    steps.append(C.if_("bool_TipsStart", "True", operator="Matches"))
    steps.append(C.eject_tips("temp_TipSource"))
    steps.append(C.end_if())
    steps.append(C.comment("pump off, stations closed, no tips mounted"))

    m.steps = steps
    for s in m.steps:
        s.ensure_vid()
    return m


def generate(names: list[str], tag: str = "", concurrent: bool = True,
             source: str = "protocols.txt"):
    """``source`` is a file beside this script; the method is told the
    copy of it that lives in the workspace, because the script reads it
    from there rather than from the repository."""
    here = Path(__file__).with_name(source)
    protocols = P.read(str(here))
    batch = [protocols[n] for n in names]
    # The script reads the protocols at run time, so the file has to be
    # where the workspace can see it, not only in the repository.
    deployed = Path(SCRIPTS_DIR) / here.name
    deployed.write_bytes(here.read_bytes())
    # The worktable has to be the real one: Buffer_01..12, RPC_01..04,
    # TipsBuff_01..12. Nothing else on this deck has the plates a
    # protocol names, and an Aspirate against a plate that is not on the
    # worktable fails with "can not locate a top-most plate".
    template = Method.read(str(METHODS / WORKTABLE_FROM))

    wanted = {(s.vacuum, i) for i, b in enumerate(batch) for s in b.steps}
    for vacuum, slot in sorted(wanted):
        filename, sub = build_submethod(vacuum, slot, template, tag)
        sub.write(str(METHODS / "Submethods" / filename))
        print("sub   ", filename)

    driver = build_driver(batch, template, tag, concurrent,
                          names=tuple(names), protocol_file=str(deployed))
    name = f"AGENT Task11 Driver{tag}.met"
    driver.write(str(METHODS / name))
    print("driver", name, f"({len(driver.steps)} steps)")
    print("       maxSteps =", P.longest(batch),
          "| active slots =", sum(1 for b in batch if b),
          "| concurrent =", concurrent)
    return driver


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--file=")]
    generate(args[1:] or ["M1", "M2", "M3", "M4"],
             tag=f" {args[0]}" if args else "",
             concurrent="--serial" not in sys.argv,
             source=flags[0].split("=", 1)[1] if flags else "protocols.txt")
