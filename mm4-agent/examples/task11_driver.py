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
    pm   priority, highest first     1 .. PrioRange
    c    cycle within the step       1 .. Cur_CyclesMax
    p    slot                        0 .. Cur_SlotCount
    s    pass within the transfer    1 .. Cur_Pass
         skip if this slot is done, else wait for its vacuum and run it

Task 12 added ``s``: a volume larger than a tip becomes several passes
of the same transfer, and the pass loop is the innermost thing of all.
It sits **inside** the slot body and after the tips, which is what makes
the passes reuse one set of tips -- the source and the destination do
not change between them. Its bound is the slot's own pass count and not
a maximum across slots, because there is nothing to keep in step: the
passes of one step happen back to back on one plate.
"""
import hashlib
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import commands as C
import protocol as P
import scriptcheck
from met import Method

SUBMETHODS = r"C:\MethodManager4\Workspaces\LO5042\Methods\Submethods"
METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")

IDLE, ACTIVE = "Idle", "Active"

#: The script emits the lists; MM4 parses them. Cyrus's split.
SCRIPT = "AGENT_Protocol.cs"
#: Whose worktable to inherit. Cyrus: assume the RPC plates are
#: already loaded on the vac deck.
WORKTABLE_FROM = "NGS Multiple Column Types_GN.met"
#: MM4 has no Continue, so one is built from a Label at the end of the
#: slot body and a Go To Label that jumps to it.
#: Cyrus's name for it, 2026-12-30.
CONTINUE = "Continue"
#: The second delimiter, between the passes inside one slot's entry.
#: ``+`` still separates the slots. See protocol.pass_volumes_for.
PASS = "~"
#: Task 13. One status for the reader, because there is one reader.
#: Active while a plate is on it, Idle when it is free, and the driver
#: will not move a plate onto it while it reads.
READ_STATUS = "ReadStatus"
#: The tip box the prep mix borrows. Tips go back to it, not to waste:
#: the mix puts back what it took, so they are no dirtier than the
#: plate they came from.
PREP_TIPS = "TipsBuff_01"
SCRIPTS_DIR = r"C:\MethodManager4\Workspaces\LO5042\Scripts"
PROTOCOL_FILE = SCRIPTS_DIR + r"\deck.txt"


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
    m.properties["UserPermission"] = True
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


def build_read_submethod(slot: int, template: Method,
                         tag: str) -> tuple[str, Method]:
    """One plate's read: Active on entry, the wait, the values, Idle on exit.

    Same shape as a vacuum sub, for the same reason -- Cyrus: *"each sub
    method starts with 'active' and completing returns 'idle'"* -- and
    because the driver gates on the status exactly as it does there.

    The wait is baked in at build time rather than read from a variable:
    the duration is a function of the slot and the generator knows the
    slot, so a variable would only add a way for the two to disagree.

    The values come out of the script AFTER the wait, which is when a
    real reader would report them. They are generated, and the log line
    the script writes says so.
    """
    name = f"Read{slot}"
    seconds = P.read_seconds(slot, simulated=True)
    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps
    m.steps = [
        C.comment(f"AGENT {name}: {P.read_seconds(slot)}s on the instrument, "
                  f"{seconds}s simulated; values are GENERATED"),
        C.assign(ACTIVE, READ_STATUS),
        C.wait(seconds),
        # Which plate's values to produce -- set AFTER the wait, not at
        # entry. A concurrent sub shares the workspace's variables with
        # the driver that started it, and the driver runs on while this
        # one waits. Set at entry, this was overwritten before the wait
        # ended and both reads reported slot 1. The only safe moment to
        # write a shared variable is immediately before reading it.
        C.assign(str(slot), "Cur_ReadSlot"),
        C.assign("read", "Cur_ProtocolMode"),
        C.run_script(SCRIPT),
        # Idle last and always reached, or the driver waits forever on a
        # reader that is in fact free.
        C.assign(IDLE, READ_STATUS),
    ]
    for s in m.steps:
        s.ensure_vid()
    return f"AGENT {name}{tag}.met", m


def _destack(slot_var: str, park_var: str, what: str) -> list:
    """Lift a slot's column plate off, so the elution plate underneath is
    reachable by the gripper and open to the head."""
    return [C.comment(f"AGENT de-stack {what}: #{slot_var}# -> #{park_var}#"),
            C.move_plate(slot_var, park_var)]


def read_phase(tag: str, concurrent: bool = True) -> list:
    """Move each plate to the reader, read it, bring it back.

    The pipeline, which is the whole point of the task::

        wait for the reader              (it holds one plate)
        put the last plate back together (elution home, column on top)
        put this one in
        start its read, concurrently     <-- does not block
        de-stack and mix the NEXT plate  <-- happens while the read runs
        round again

    The prep is *inside* the read, not before or after it, and that is
    the claim the run has to support. Serialising the whole thing would
    pass every other check in this file.

    The prep is real work, not a sleep: the next plate's column plate has
    to come off before its eluate can be read, and mixing the eluate is
    what a person does before reading it. Both are things the reader
    would otherwise be waiting for.
    """
    steps: list = []
    steps.append(C.comment("AGENT read phase"))
    steps.append(C.assign("readplan", "Cur_ProtocolMode"))
    steps.append(C.run_script(SCRIPT))
    steps.append(C.assign(IDLE, READ_STATUS))
    steps.append(C.assign(PREP_TIPS, "Read_Tips"))
    # What the reader is holding, and where that plate's column plate is
    # parked. Both empty before the first plate goes in, which is why the
    # put-back is behind an If: a Move Plate to "" is a move to nowhere.
    steps.append(C.assign("", "Read_Holding"))
    steps.append(C.assign("", "Read_HoldingPark"))

    # The first plate has nobody reading ahead of it, so its de-stack
    # cannot be anyone's overlap. It is the pipeline's fill.
    steps.append(C.list_parser("Read_Locs", "", "Cur_ReadLoc", index=0))
    steps.append(C.list_parser("Read_Parks", "", "Cur_ReadPark", index=0))
    steps.extend(_destack("Cur_ReadLoc", "Cur_ReadPark", "the first plate"))

    steps.append(C.begin_loop("r"))
    steps.append(C.list_parser("Read_Locs", "r", "Cur_ReadLoc"))
    steps.append(C.list_parser("Read_Parks", "r", "Cur_ReadPark"))
    # Deliberately NOT Cur_ReadSlot: that one belongs to the read sub,
    # which is concurrent. Two writers on one variable is the bug above
    # waiting to come back the next time a step is reordered.
    steps.append(C.list_parser("Read_Slots", "r", "Cur_ReadQueueSlot"))
    steps.append(C.list_parser("Read_Preps", "r", "Cur_PrepPlate"))
    steps.append(C.assign(
        f"{SUBMETHODS}\\AGENT Read#Cur_ReadQueueSlot#{tag}.met",
        "Cur_ReadSubPath"))

    # One reader, one plate. Waiting here rather than after starting the
    # read is what makes the queue a queue.
    steps.append(C.wait_for_variable(READ_STATUS, IDLE))

    steps.append(C.if_("Read_Holding", "", operator="Matches"))
    steps.append(C.comment("AGENT reader empty, nothing to put back"))
    steps.append(C.else_())
    # Elution plate home FIRST, then its column plate on top of it. The
    # other order stacks the column plate on an empty location and then
    # asks the gripper to put a plate under it.
    steps.append(C.comment("AGENT reader -> #Read_Holding#, "
                           "then #Read_HoldingPark# on top"))
    steps.append(C.move_plate("Read_Reader", "Read_Holding"))
    steps.append(C.move_plate("Read_HoldingPark", "Read_Holding"))
    steps.append(C.end_if())

    steps.append(C.comment("AGENT #Cur_ReadLoc# -> reader #Read_Reader#"))
    steps.append(C.move_plate("Cur_ReadLoc", "Read_Reader"))
    steps.append(C.assign("#Cur_ReadLoc#", "Read_Holding"))
    steps.append(C.assign("#Cur_ReadPark#", "Read_HoldingPark"))

    # Active before the sub starts, not only inside it. The sub sets it
    # too, as Cyrus's template requires, but the sub is concurrent: the
    # driver can reach the next iteration's Wait For Variable before the
    # sub's first step has run, read Idle, and take the plate out from
    # under a read that has not started. Setting it on this side closes
    # that window; the sub setting it again costs nothing.
    steps.append(C.assign(ACTIVE, READ_STATUS))
    # wait=True makes this a queue rather than a pipeline: the prep
    # then happens after the read instead of during it. That is what
    # --serial builds, and it is how the overlap check is falsified --
    # a run that is wrong in exactly the way the task is about.
    steps.append(C.run_sub(filename_variable="Cur_ReadSubPath",
                           wait=not concurrent))

    # ... and this is the overlap. Everything from here to the Loop Until
    # runs while the plate above is being read.
    steps.append(C.if_("Cur_PrepPlate", P.SKIP, operator="Matches"))
    steps.append(C.comment("AGENT nothing left to prep"))
    steps.append(C.else_())
    steps.append(C.comment("AGENT prep #Cur_PrepPlate# while slot "
                           "#Cur_ReadQueueSlot# reads"))
    steps.append(C.expression("#r#+1", "Cur_NextR"))
    steps.append(C.list_parser("Read_Locs", "Cur_NextR", "Cur_NextLoc"))
    steps.append(C.list_parser("Read_Parks", "Cur_NextR", "Cur_NextPark"))
    steps.extend(_destack("Cur_NextLoc", "Cur_NextPark", "the next plate"))
    steps.append(C.load_tips("Read_Tips"))
    steps.append(C.aspirate("Cur_PrepPlate", vi_variable="Read_MixVI"))
    steps.append(C.dispense("Cur_PrepPlate", vi_variable="Read_MixVI"))
    steps.append(C.eject_tips("Read_Tips"))
    steps.append(C.end_if())
    steps.append(C.loop_until("r", "Read_Count"))

    # The last plate is still in the reader, still reading.
    steps.append(C.wait_for_variable(READ_STATUS, IDLE))
    steps.append(C.if_("Read_Holding", "", operator="Matches"))
    steps.append(C.comment("AGENT nothing was read"))
    steps.append(C.else_())
    steps.append(C.comment("AGENT reader -> #Read_Holding#, the last one"))
    steps.append(C.move_plate("Read_Reader", "Read_Holding"))
    steps.append(C.move_plate("Read_HoldingPark", "Read_Holding"))
    steps.append(C.end_if())
    steps.append(C.comment("every plate read, re-stacked and back on the deck"))
    return steps


def build_driver(batch: list[P.Protocol | None], template: Method,
                 tag: str, concurrent: bool = True,
                 names: tuple[str, ...] = (),
                 protocol_file: str = PROTOCOL_FILE,
                 read: bool = True) -> Method:
    slots = len(batch)
    names = names or tuple(b.name if b else P.SKIP for b in batch)
    m = Method()
    m.properties = dict(template.properties)
    # Runnable at the User level, which the template it inherits from is
    # not. MM4 refuses a method whose UserPermission is False with
    # "MethodPermissionLevelNotUser" unless somebody has logged in as
    # Manager or Administrator, and the remote API cannot log in -- so
    # an unattended run depends on whoever used MM4 last.
    #
    # It is a property of THIS generated training method and nothing
    # wider: no workspace setting, no user level, no password. Cyrus's
    # own methods keep whatever they have.
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    steps = [
        C.comment("AGENT Task11 driver. Slots run their own protocols; "
                  "one slot's vacuum must not hold up another."),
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

    steps.append(C.begin_loop("k"))
    # One script call per pass. It emits Cur_Reagents, Cur_VacProfs,
    # Cur_Cycles, Cur_Priorities, Cur_CyclesMax and Cur_Volumes for this
    # k, and writes what it emitted to the log -- which is the whole
    # reason it is a script and not thirty steps.
    steps.append(C.assign("step", "Cur_ProtocolMode"))
    steps.append(C.run_script(SCRIPT))

    # The priority sweep sits INSIDE k and OUTSIDE c, which is Cyrus's
    # arrangement and not the one tried first.
    #
    # The first attempt put the sweep outermost, on the reading that
    # priority reorders a protocol's own steps. It ran clean, but it
    # made k count the steps at the current priority instead of the
    # steps of the protocol, so k stopped meaning "which step are we
    # on" and the slots drifted out of step with each other. Cyrus:
    # "since we are parallelising by step, that should be our parent".
    # Here priority orders the slots against each other within a step,
    # and all of a priority's cycles finish before the next priority
    # starts.
    #
    # The mask is the counter. It starts at the highest priority and is
    # decremented after each cycles loop, so the sweep descends while
    # the loop counter ascends -- MM4 accepts a StepSize of -1 and does
    # not honour it.
    steps.append(C.expression("#PrioMax#", "Cur_PriorityMask"))
    steps.append(C.begin_loop("pm"))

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
        # The VIs come down as lists and are parsed per slot like
        # everything else. Cyrus: "just to keep execution strategy
        # similar (and if plates have different wells on/off), also
        # easier for operators to recover if all structured the same".
        C.list_parser("Cur_AspVIs", "p", "Cur_AspVIList"),
        C.list_parser("Cur_DispVIs", "p", "Cur_DispVIList"),
        # Task 12. How many tipfuls this slot's step takes, and what
        # each one is -- both parsed out per slot like everything
        # else, and both still lists, because a slot's entry holds one
        # value per pass.
        C.list_parser("Cur_Passes", "p", "Cur_Pass"),
        C.list_parser("Cur_PassVols", "p", "Cur_PassVolList"),
        C.assign(f"{SUBMETHODS}\\AGENT #Cur_VacProf##p#{tag}.met",
                 "Cur_VacProfPath"),
        C.list_parser("Cur_Priorities", "p", "Cur_Priority"),
    ]
    # Three reasons to sit this pass out, each its own test, and the
    # order matters.
    #
    # 1. No step k at all. Every field for that slot is &, and & is not
    #    a number. This has to come FIRST: == and >= are numeric, and
    #    MM4 stops the method with "contents '&' can not be resolved as
    #    a numeric value". That is what it did here, at k=4, where M1
    #    has run out of steps -- three steps after the pass that looked
    #    perfect.
    steps.append(C.if_("Cur_Cycle", P.SKIP, operator="Matches"))
    steps.append(C.go_to_label(CONTINUE))
    steps.append(C.end_if())
    # 2. Not this slot's turn at this priority: a lower priority waits
    #    for a higher one to finish all of its cycles.
    #
    #    An equality with the jump in the Else. MM4 does have a
    #    not-equal -- "!=", for numbers -- but the first version used
    #    "<>", which it accepted and then evaluated false every pass,
    #    so no slot ever sat out and every priority did everyone's work
    #    while the method reported Success. Cyrus on the shape kept
    #    here: "your strategy works fine for mask". The Else also keeps
    #    the positive case the one that is spelled out, which is the
    #    one an operator reads for.
    steps.append(C.if_("Cur_Priority", operator="==",
                       value_variable="Cur_PriorityMask"))
    steps.append(C.comment("this slot's turn at this priority"))
    steps.append(C.else_())
    steps.append(C.go_to_label(CONTINUE))
    steps.append(C.end_if())
    # 3. Out of cycles while another slot catches up.
    steps.append(C.if_("c", operator=">=", value_variable="Cur_Cycle"))
    steps.append(C.go_to_label(CONTINUE))
    steps.append(C.end_if())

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

    # The pass loop. Everything above it happens once per transfer;
    # everything in it happens once per tipful.
    #
    # The tips are loaded above and ejected nowhere near here, which is
    # the reuse task 12 asks for: the passes of one step go from the
    # same buffer to the same wells, so throwing the tips away between
    # them would be waste and a contamination risk for no gain.
    #
    # Begin Loop writes s = 0 every time the slot body is entered, so
    # the counter cannot carry over from the slot before -- which is
    # the EVO failure this task exists to avoid, where a split-volume
    # loop ran with a count left behind by the previous plate and
    # stopped at 48 of 96 samples. Proved by the log, not by this
    # comment: BIG1 needs three passes at step 1 where BIG2 needs one,
    # and the reverse at step 3.
    steps.append(C.begin_loop("s"))
    steps.append(C.list_parser("Cur_AspVIList", "s", "Cur_AspVI",
                               delimiter=PASS))
    steps.append(C.list_parser("Cur_DispVIList", "s", "Cur_DispVI",
                               delimiter=PASS))
    steps.append(C.list_parser("Cur_PassVolList", "s", "Cur_PassVol",
                               delimiter=PASS))
    steps.append(C.comment("AGENT pass #s# of #Cur_Pass#, #Cur_PassVol#uL, "
                           "#BufferSource# -> #Cur_DestPlate#"))
    steps.append(C.aspirate("BufferSource", vi_variable="Cur_AspVI"))
    steps.append(C.dispense("Cur_DestPlate", vi_variable="Cur_DispVI"))
    steps.append(C.loop_until("s", "Cur_Pass"))

    steps.append(C.assign("#TipSource#", "temp_TipSource"))

    # The variable's NAME cannot be interpolated, so one branch per slot.
    for slot in range(slots):
        steps.append(C.if_("p", str(slot)) if slot == 0
                     else C.else_if("p", str(slot)))
        steps.append(C.wait_for_variable(status_variable(slot), IDLE))
    steps.append(C.end_if())

    steps.append(C.run_sub(filename_variable="Cur_VacProfPath",
                           wait=not concurrent))

    # MM4 has no Continue, so one is built: a label as the last line of
    # the body, immediately before Loop Until. Cyrus confirmed this
    # placement and the name. Anything after the loop -- here the mask
    # decrement -- is still reached, because the jump lands inside the
    # loop rather than past it.
    steps.append(C.label(CONTINUE))
    # Positions, not live plates: see Cur_SlotCount in the script.
    steps.append(C.loop_until("p", "Cur_SlotCount"))
    steps.append(C.loop_until("c", "Cur_CyclesMax"))
    # Down one priority, now that every cycle at this one is done.
    steps.append(C.expression("#Cur_PriorityMask#-1", "Cur_PriorityMask"))
    steps.append(C.loop_until("pm", "PrioRange"))
    # k counts the protocol's own steps again, which is what makes it
    # the thing the slots are kept in step on.
    steps.append(C.loop_until("k", "maxSteps"))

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

    # Task 13. After the protocol, not during it: the plate is only
    # worth reading once every step has run, and the gripper must not
    # move a plate out from under a vacuum. The head is empty here too,
    # which is why this comes after the eject rather than before it --
    # carrying a plate with tips on is how a tip meets a plate lip.
    if read:
        steps.extend(read_phase(tag, concurrent))

    m.steps = steps
    for s in m.steps:
        s.ensure_vid()
    return m


def _stamp(method) -> str:
    """A short hash of what the method actually does.

    Over the step names and parameters, not the file bytes: the vids
    are regenerated on every build, so hashing the file would make
    every build look different even when nothing changed.
    """
    body = "\n".join(
        s.command_name + "|" + "|".join(
            f"{k}={v[1]}" for k, v in sorted(s.parameters.items())
            if k != "VID")
        for s in method.steps)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:8]


def checkpoint(label: str) -> Path:
    """Copy the current driver and submethods somewhere revertible.

    Cyrus: "unless we're at a solid point we want to save, in that
    case, maybe have a checkpoint folder for an easy spot to revert to
    while testing new strategies."
    """
    into = METHODS / "Checkpoints" / label
    (into / "Submethods").mkdir(parents=True, exist_ok=True)
    kept = []
    for src in sorted(METHODS.glob("AGENT Task11 Driver*.met")):
        shutil.copy2(src, into / src.name)
        kept.append(src.name)
    for src in sorted((METHODS / "Submethods").glob("AGENT Read*.met")):
        shutil.copy2(src, folder / src.name)
    for src in sorted((METHODS / "Submethods").glob("AGENT *_Vac*.met")):
        shutil.copy2(src, into / "Submethods" / src.name)
        kept.append("Submethods/" + src.name)
    print(f"checkpoint {label}: {len(kept)} file(s) -> {into}")
    return into


def generate(deck_file: str = "deck.txt", tag: str = "",
             concurrent: bool = True):
    """Build the driver and its vacuum submethods for one deck.

    The protocols live in the C# script, as Cyrus asked; the deck file
    says only which protocol is on which plate. Python reads both from
    the same places the script does, so there is no second copy of the
    protocols to drift.
    """
    here = Path(__file__).parent
    script = Path(SCRIPTS_DIR) / SCRIPT

    # Compile the script before anything else. A C# mistake used to
    # surface only when MM4 reached the first Run Script -- after the
    # method had started and done real work -- and finding it needed
    # MM4 open and somebody to have opened it. csc and MM4's own two
    # assemblies are enough to catch it here instead.
    ok, report = scriptcheck.compile_script(
        here.parent / "scripts" / SCRIPT)
    if not ok:
        raise SystemExit("the script does not compile; nothing was "
                         "deployed:\n" + report)
    if report != "ok":
        print("  script compile:", report)
    library = P.read_csharp(str(script))
    deck_here = here / deck_file
    batch = P.read_deck(str(deck_here), library)

    asked = P.deck_names(str(deck_here))
    unknown = [f"plate {i + 1} asks for {n!r}" for i, n in enumerate(asked)
               if n and n not in library]
    if unknown:
        # The script leaves the plate empty and logs it. Saying it here
        # too means a typo is caught before a run rather than during it.
        print("  no such protocol:", "; ".join(unknown))
        print("  defined in", script.name + ":", ", ".join(sorted(library)))
    if not any(batch):
        raise SystemExit(f"{deck_file} puts no known protocol on any plate")

    # The script reads the deck at run time, so it has to be where the
    # workspace can see it, not only in the repository.
    deployed = Path(SCRIPTS_DIR) / deck_here.name
    deployed.write_bytes(deck_here.read_bytes())

    # And so does the script itself. It used to be copied by hand, and
    # on 2026-12-31 that cost a run: the repository's script emitted
    # Read_Parks, the workspace's older copy did not, and the method
    # failed 90 seconds in with "Variable 'Read_Parks' does not exist".
    # The method, the deck and the script are one artefact and have to
    # be deployed together or the stamp guards nothing -- the stamp is
    # over the METHOD's steps, and a stale script leaves it matching.
    repo_script = here.parent / "scripts" / SCRIPT
    if script.read_bytes() != repo_script.read_bytes():
        print("  deploying", SCRIPT, "(the workspace copy was out of date)")
    script.write_bytes(repo_script.read_bytes())

    # The worktable has to be the real one: Buffer_01..12, RPC_01..04,
    # TipsBuff_01..12. Nothing else on this deck has the plates a
    # protocol names, and an Aspirate against a plate that is not on
    # the worktable fails with "can not locate a top-most plate".
    template = Method.read(str(METHODS / WORKTABLE_FROM))

    wanted = {(s.vacuum, i) for i, b in enumerate(batch) if b
              for s in b.steps}
    for vacuum, slot in sorted(wanted):
        filename, sub = build_submethod(vacuum, slot, template, tag)
        sub.write(str(METHODS / "Submethods" / filename))
        print("sub   ", filename)

    # Task 13: one read sub per LIVE slot. An empty slot has no plate
    # to read, so no sub is written for it and the script's queue never
    # names one.
    for slot, protocol in enumerate(batch):
        if protocol is None:
            continue
        filename, sub = build_read_submethod(slot, template, tag)
        sub.write(str(METHODS / "Submethods" / filename))
        print("sub   ", filename,
              f"({P.read_seconds(slot, simulated=True)}s simulated)")

    driver = build_driver(batch, template, tag, concurrent,
                          protocol_file=str(deployed))

    # One name, overwritten. Cyrus, 2026-12-30: "ideally if we could
    # just save/close/edit/save/close/run instead of a new ones each
    # time that would help me keep track".
    #
    # The reason it used to need a fresh name each time is that MM4
    # runs the copy in its open editor tab, not the file on disk, so an
    # overwrite can be run as the old method and report Success. The
    # stamp below is what makes reusing the name safe: the first step
    # of the driver logs a hash of its own steps, and the run is only
    # believed if the log carries the hash of the file that was just
    # written. A stale tab shows up as a mismatch in the first second
    # rather than as a clean-looking run of the wrong method.
    stamp = _stamp(driver)
    driver.steps.insert(0, C.comment(f"build {stamp}"))
    for step in driver.steps:
        step.ensure_vid()

    name = f"AGENT Task11 Driver{tag}.met"
    driver.write(str(METHODS / name))
    (METHODS / name).with_suffix(".stamp").write_text(stamp, encoding="utf-8")
    print("driver", name, f"({len(driver.steps)} steps) build {stamp}")
    print("       plates:", ", ".join(
        f"{i + 1}={b.name if b else '-'}" for i, b in enumerate(batch)))
    print("       maxSteps =", P.longest(batch),
          "| active slots =", sum(1 for b in batch if b),
          "| concurrent =", concurrent)
    return driver


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    deck = [a for a in sys.argv[1:] if a.startswith("--deck=")]
    save = [a for a in sys.argv[1:] if a.startswith("--checkpoint=")]

    if save:
        # Before overwriting, not after: the point of a checkpoint is
        # the state you want to come back to.
        checkpoint(save[0].split("=", 1)[1])

    generate(deck_file=deck[0].split("=", 1)[1] if deck else "deck.txt",
             tag=f" {args[0]}" if args else "",
             concurrent="--serial" not in sys.argv)
