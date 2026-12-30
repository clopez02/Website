"""Tips, the way this lab actually does them.

Cyrus, 2026-12-29, correcting what tasks 1-9 did:

- **``Set Tip Type`` is not how you pick up tips.** Use **Load Tips** with
  motion profile ``Tip Load``, and **Eject Tips** with ``Tip Eject``. The
  workspace agrees: 120 ``Load Tips`` steps against 6 ``Set Tip Type``, and
  all six of those set ``tipTypeName`` to ``None``.
- **Never pipette from teach labware.** ``Teach96_DDX`` exists for physically
  teaching coordinates. Every practice method up to task 9 used it, which is
  the correctness bug this module exists to fix.
- **Buffer tips are loaded by reagent and ejected back**, so they can be
  reused: ``TipsBuff_01``, ``TipsBuff_02`` ...
- **Disposable sample tips come from boxes with a counter**, ``TipsDisp_1``
  to ``TipsDisp_X``, stepped ``t += 1`` so a contaminated tip is never
  picked up twice. In a method that is the ``plateVariable`` field, which the
  workspace's own methods use 183 times (as ``TipSource``) against naming a
  box outright.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from met import Method, Step

#: Labware that exists to teach coordinates, not to pipette from.
TEACH_LABWARE = frozenset({"Teach96_DDX"})

#: Motion profiles, from the workspace's own methods and from Cyrus.
LOAD_PROFILE = "Tip Load"
EJECT_PROFILE = "Tip Eject"

_DEVICE_ID = "2776287b-aaeb-4fcc-9481-c994542e4ade"
_LOAD_COMMAND_ID = "1d04aba5-dc42-e044-e57e-311ff530b30f"
_SETTIP_COMMAND_ID = "6d780e53-2cc5-c0be-42fc-636b5f1c7709"
_EJECT_COMMAND_ID = "6ba4bf72-4115-3e40-0495-ad84983cf2e8"

_STR = "System.String, mscorlib"
_DBL = "System.Double, mscorlib"
_U32 = "System.UInt32, mscorlib"

PIPETTING = ("Aspirate", "Dispense", "Mix")


def tipbox_types(workspace: str | Path) -> dict[str, str]:
    """``name -> Id`` for every tipbox the workspace defines."""
    path = Path(workspace) / "User.TipboxType.config"
    root = ET.parse(str(path)).getroot()
    return {lw.findtext("Name") or "": lw.findtext("Id") or "" for lw in root}


def clear_tips_step() -> Step:
    """``Set Tip Type(None)``, which **clears** the head's tip state.

    This is what ``Set Tip Type`` is for, and tasks 1-9 had it wrong. All six
    of the workspace's own uses set ``tipTypeName`` to ``None``, and one sits
    directly before a ``Load Tips`` (``900 DDX96 VVP LiquidOQ 150uL``, steps
    3 and 4).

    It matters because **the simulated head keeps its tips between runs**. A
    method that loads tips without clearing first fails with *"Command 'Load
    Tips(VVP96)' can not have an existing tip type"* whenever the run before
    it left tips on.
    """
    return Step(
        command_name="Set Tip Type(VVP96)",
        command_id=_SETTIP_COMMAND_ID,
        device_id=_DEVICE_ID,
        parameters={
            "tipTypeName": (_STR, "None"),
            "height": (_DBL, "2"),
            "motionProfileName": (_STR, "Default"),
            "commandFlags": (_U32, "15"),
            "commandFlagsSrc": (_U32, "15"),
            "commandFlagsDst": (_U32, "15"),
        },
    )


def load_tips_step(plate: str = "", plate_variable: str = "") -> Step:
    """A ``Load Tips`` step, parameters copied from a method that runs.

    Give either a box by name or a variable holding one. The variable is the
    house style, because that is what a disposable-tip counter writes to.
    """
    if not plate and not plate_variable:
        raise ValueError("Load Tips needs a tip box, by name or by variable")
    return Step(
        command_name="Load Tips(VVP96)",
        command_id=_LOAD_COMMAND_ID,
        device_id=_DEVICE_ID,
        parameters={
            "loadZForceFraction": (_DBL, "0.3"),
            "plate": (_STR, plate),
            "plateVariable": (_STR, plate_variable),
            "motionProfileName": (_STR, LOAD_PROFILE),
            "commandFlags": (_U32, "9"),
            "commandFlagsSrc": (_U32, "15"),
            "commandFlagsDst": (_U32, "15"),
        },
    )


def eject_tips_step(plate: str = "", plate_variable: str = "",
                    height: str = "15") -> Step:
    """An ``Eject Tips`` step, ejecting back to the box it came from.

    Ejecting to the same box is what makes buffer tips reusable. A
    disposable-tip method steps its counter first, so the tip goes back to a
    box that will not be loaded from again.
    """
    if not plate and not plate_variable:
        raise ValueError("Eject Tips needs a tip box, by name or by variable")
    return Step(
        command_name="Eject Tips(VVP96)",
        command_id=_EJECT_COMMAND_ID,
        device_id=_DEVICE_ID,
        parameters={
            "plate": (_STR, plate),
            "plateVariable": (_STR, plate_variable),
            "height": (_DBL, height),
            "motionProfileName": (_STR, EJECT_PROFILE),
            "commandFlags": (_U32, "3"),
            "commandFlagsSrc": (_U32, "15"),
            "commandFlagsDst": (_U32, "15"),
        },
    )


def worktable_labware(method: Method) -> list[tuple[str, str, str]]:
    """``(plate name, labware name, category)`` for everything placed."""
    found = []
    for mapping in method.worktable_maps:
        for comp in mapping.iter("Complex"):
            props = comp.find("Properties")
            if props is None:
                continue
            got = {s.get("name"): s.get("value", "")
                   for s in props.findall("Simple")}
            if "Name" in got and "LabwareName" in got:
                found.append((got["Name"], got["LabwareName"],
                              got.get("Category", "")))
    return found


def retype_labware(method: Method, plate: str, labware_name: str,
                   labware_id: str) -> bool:
    """Point one placed plate at a different labware definition.

    The map names labware by **both** name and Id, and MM4 validates the Id,
    so changing one without the other gives a method that will not load.
    """
    changed = False
    for mapping in method.worktable_maps:
        for comp in mapping.iter("Complex"):
            props = comp.find("Properties")
            if props is None:
                continue
            simples = {s.get("name"): s for s in props.findall("Simple")}
            if simples.get("Name") is not None \
                    and simples["Name"].get("value") == plate:
                if "LabwareName" in simples:
                    simples["LabwareName"].set("value", labware_name)
                    changed = True
                if "LabwareId" in simples:
                    simples["LabwareId"].set("value", labware_id)
    return changed


def check_tips(method: Method) -> list[str]:
    """Problems with how a method handles tips. Empty means none found.

    Three things, in the order they bite:

    1. pipetting from teach labware, which is not meant to be pipetted from;
    2. pipetting with no ``Load Tips`` before it;
    3. loading tips and never ejecting them.
    """
    problems = []
    tipboxes = {name: labware for name, labware, cat in worktable_labware(method)
                if cat == "Tipbox"}

    for name, labware in sorted(tipboxes.items()):
        if labware in TEACH_LABWARE:
            problems.append(
                f"tip box {name!r} is {labware!r}, which is teach labware -- "
                f"it is for physically teaching coordinates, not for "
                f"aspirating or dispensing")

    loaded_at = None
    ejected = False
    for i, step in enumerate(method.steps):
        if step.command_name.startswith("Load Tips"):
            loaded_at = i
            profile = step.param("motionProfileName", "")
            if profile != LOAD_PROFILE:
                problems.append(
                    f"step {i + 1} loads tips with motion profile "
                    f"{profile!r}; this lab uses {LOAD_PROFILE!r}")
        elif step.command_name.startswith("Eject Tips"):
            ejected = True
            profile = step.param("motionProfileName", "")
            if profile != EJECT_PROFILE:
                problems.append(
                    f"step {i + 1} ejects tips with motion profile "
                    f"{profile!r}; this lab uses {EJECT_PROFILE!r}")
        elif step.command_name.startswith("Set Tip Type"):
            kind = step.param("tipTypeName", "")
            if kind != "None":
                problems.append(
                    f"step {i + 1} sets the tip type to {kind!r}; Set Tip Type "
                    f"is for clearing the head with 'None', not for picking "
                    f"up tips -- use Load Tips")
        elif step.command_name.startswith(PIPETTING) and loaded_at is None:
            problems.append(
                f"step {i + 1} is {step.command_name!r} with no Load Tips "
                f"before it")
            loaded_at = -1  # say it once

    if loaded_at is not None and loaded_at >= 0 and not ejected:
        problems.append("tips are loaded and never ejected")
    return problems


def disposable_box(counter: int, prefix: str = "TipsDisp_") -> str:
    """The name of the ``counter``-th disposable sample-tip box.

    Cyrus's convention: boxes on the deck, a counter stepped ``t += 1``, so a
    contaminated tip is never picked up twice. Counting starts at 1.
    """
    if counter < 1:
        raise ValueError(f"tip box counter starts at 1, not {counter}")
    return f"{prefix}{counter}"


def buffer_box(reagent: str, index: int = 1, prefix: str = "TipsBuff_") -> str:
    """The name of a buffer tip box, which is loaded and ejected back.

    Named per reagent so the same tips serve the same buffer all run.
    """
    del reagent  # named for the caller's sake; the box carries the index
    return f"{prefix}{index:02d}"


def place_labware(method: Method, location: str, name: str,
                  labware_name: str, labware_id: str,
                  category: str = "Plate", capacity: str = "4") -> None:
    """Put a piece of labware on the method's worktable, at ``location``.

    The map names labware by **both** name and Id and MM4 validates the Id,
    so both have to be right or the method will not load.
    """
    for mapping in method.worktable_maps:
        items = None
        for coll in mapping.iter("Collection"):
            if coll.get("name") == "LabwareStackElems":
                continue
            items = coll.find("Items")
            if items is not None:
                break
        if items is None:
            continue
        entry = ET.fromstring(
            '<Complex><Properties>'
            '<Collection name="LabwareStackElems">'
            f'<Properties><Simple name="Capacity" value="{capacity}" /></Properties>'
            '<Items><Complex><Properties>'
            f'<Simple name="Name" value="{name}" />'
            '<Simple name="BarcodeId" value="" />'
            f'<Simple name="LabwareName" value="{labware_name}" />'
            f'<Simple name="LabwareId" value="{labware_id}" />'
            f'<Simple name="Category" value="{category}" />'
            '</Properties></Complex></Items></Collection>'
            f'<Simple name="LocationName" value="{location}" />'
            '</Properties></Complex>')
        items.append(entry)
        return
    raise ValueError("the method has no worktable map to place labware on")


#: The one waste definition this workspace has, and the location Cyrus set
#: aside for it on 2026-12-29.
WASTE_LABWARE = ("Waste", "7bebcd21-856e-4c58-aadb-52e57083e335")
WASTE_LOCATION = "Loc_36"
