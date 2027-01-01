"""Which shape of Move Plate(Gripper) actually moves a plate?

The workspace's own examples disagree with each other. One uses
``_sourceVariable`` with no ``_sourceByLocation``; another uses
``_source`` with it; the destination end takes a variable *and* the
by-location flag happily. Our step copied the destination's shape onto
the source and MM4 ignored the flag, looking for a *plate* called
Loc_38.

Rather than guess again, ask MM4. Each variant moves Elution_01's stack
location to the reader location and straight back, so a pass leaves the
deck as it found it, and the log says which step failed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import commands as C          # noqa: E402
from met import Method, Step  # noqa: E402

METHODS = Path(r"C:\MethodManager4\Workspaces\LO5042\Methods")
TEMPLATE = "NGS Multiple Column Types_GN.met"
HOME, READER = "Loc_38", "Loc_49"


def variant(**overrides) -> Step:
    step = C.move_plate("X", "Y")
    for name, value in overrides.items():
        if value is None:
            step.parameters.pop(name, None)
        else:
            step.parameters[name] = (C.BOOL if value in ("True", "False")
                                     else C.STR, value)
    step.ensure_vid()
    return step


def main() -> int:
    template = Method.read(str(METHODS / TEMPLATE))
    m = Method()
    m.properties = dict(template.properties)
    m.properties["UserPermission"] = True
    m.only_properties = template.only_properties
    m.worktable_maps = template.worktable_maps

    steps = [C.comment("PROBE move plate shapes"),
             C.assign(HOME, "Probe_Home"),
             C.assign(READER, "Probe_Reader")]

    trials = [
        ("A literal both ends",
         dict(_source=HOME, _sourceVariable="", _destination=READER,
              _destinationVariable=""),
         dict(_source=READER, _sourceVariable="", _destination=HOME,
              _destinationVariable="")),
        ("B variable both ends, _source present and empty",
         dict(_source="", _sourceVariable="Probe_Home",
              _destination="", _destinationVariable="Probe_Reader"),
         dict(_source="", _sourceVariable="Probe_Reader",
              _destination="", _destinationVariable="Probe_Home")),
        ("C variable both ends, no _source key",
         dict(_sourceVariable="Probe_Home", _destinationVariable="Probe_Reader"),
         dict(_sourceVariable="Probe_Reader", _destinationVariable="Probe_Home")),
    ]
    for label, out, back in trials:
        steps.append(C.comment(f"PROBE {label}"))
        steps.append(variant(**out))
        steps.append(variant(**back))
    # D: exactly how the driver gets the location -- a ListParser with a
    # fixed index rather than an Assign. The Wait For Variable is the
    # readout: a Comment cannot report a value, because MM4 does not
    # interpolate them, so the only way to see what landed in the
    # variable is to assert on it and let the timeout speak.
    steps.append(C.comment("PROBE D fixed-index ListParser, as the driver does"))
    steps.append(C.assign(f"{HOME}+{READER}", "Probe_List"))
    steps.append(C.list_parser("Probe_List", "", "Probe_Parsed", index=0))
    steps.append(C.wait_for_variable("Probe_Parsed", HOME, timeout=5))
    steps.append(variant(_sourceVariable="Probe_Parsed",
                         _destinationVariable="Probe_Reader"))
    steps.append(variant(_sourceVariable="Probe_Reader",
                         _destinationVariable="Probe_Parsed"))
    # E: the destinations the read phase actually uses. Every shape of
    # the step works and the variables hold the right values, so if the
    # driver still fails the difference has to be WHERE it is moving to
    # -- and MM4's message names the source either way, which is why
    # this has to be tested rather than read off the error.
    for park in ("Loc_49", "Loc_50", "Loc_51", "Loc_52", "Loc_53"):
        steps.append(C.comment(f"PROBE E destination {park}"))
        steps.append(variant(_source=HOME, _sourceVariable="",
                             _destination=park, _destinationVariable=""))
        steps.append(variant(_source=park, _sourceVariable="",
                             _destination=HOME, _destinationVariable=""))
    # F: the source named by location but WITHOUT the flag -- the shape
    # the workspace's own example uses. The stale tab turned out to be
    # what broke the driver, so the claim that the flag is needed has
    # to be tested rather than assumed.
    steps.append(C.comment("PROBE F source by location, flag removed"))
    steps.append(variant(_sourceByLocation=None, _sourceVariable="Probe_Home",
                         _destinationVariable="Probe_Reader"))
    steps.append(variant(_sourceByLocation=None, _sourceVariable="Probe_Reader",
                         _destinationVariable="Probe_Home"))
    steps.append(C.comment("PROBE done"))

    m.steps = steps
    for s in m.steps:
        s.ensure_vid()
    name = "AGENT Probe MovePlate %s.met" % (sys.argv[1] if len(sys.argv) > 1 else "")
    m.write(str(METHODS / name))
    print(name, len(m.steps), "steps")
    for label, _, _ in trials:
        print("  ", label)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
