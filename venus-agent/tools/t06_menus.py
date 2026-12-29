"""Task 6: a start-up menu for plates, samples, volume and mixing.

The operator is asked for four things, each with a limit, and can cancel out of any
of them. Run from the runner instead, with `automated` set, the same method takes the
values it is given and asks nothing, so it can be checked without anyone at the PC.
Either way the values go through the same limits, and a value outside them ends the
method with a message rather than pipetting something unintended.

    python t06_menus.py                 # the checked runs, no dialogs
    python t06_menus.py --menus         # build only, for running it by hand in VENUS
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_trace                                  # noqa: E402
import venusrun                                     # noqa: E402
from hslgen import METHOD_DIR, Dyn, Method, first_n  # noqa: E402

#: name, prompt, lowest, highest
#: name, prompt, lowest, highest, what the box accepts, what it offers
MENU = [
    ("plates", "How many plates? (1 or 2)", 1, 2, "hslInteger", 1),
    ("samples", "How many samples per plate? (1 to 96)", 1, 96, "hslInteger", 96),
    ("volume", "Transfer volume in uL? (2 to 200)", 2, 200, "hslFloat", 50),
    ("mix", "Mix cycles at the source? (0 to 5)", 0, 5, "hslInteger", 0),
]
PLATES = [("PlateRear", "PlateFront"), ("PlateRear2", "PlateFront2")]
#: The runs that are checked without anyone at the PC.
CASES = [
    {"plates": 1, "samples": 8, "volume": 50.0, "mix": 0},
    {"plates": 2, "samples": 20, "volume": 25.0, "mix": 2},
    {"plates": 1, "samples": 96, "volume": 150.0, "mix": 0},
]


def build(plates: int, samples: int, volume: float, mix: int) -> Method:
    m = Method("T06_Menus")
    for entry in MENU:
        m.add_global(f"variable {entry[0]};")
    m.add_global("variable automated;")             # the runner sets this to 1
    m.add_global("variable answer;")
    m.add_global("variable left;")
    m.add_global("variable channels;")
    m.add_global("variable pat;")
    m.add_global("variable k;")
    m.add_global("variable columns;")
    # InputBox is a VENUS built-in. Its prompt and title are taken by reference, so
    # they have to be variables: passing the text straight in ends the run with
    # "type mismatch" inside HSLTrcLib.
    m.add_global("variable prompt;")
    m.add_global("variable title;")
    m.add_global("variable answerType;")

    # 1. The menu, when a person is running it.
    m.code("if (automated != 1)")
    m.code("{")
    m.code('  title = "VENUS agent practice";')
    for name, prompt, low, high, kind, default in MENU:
        m.code(f'  prompt = "{prompt}";')
        m.code(f"  answer = InputBox(prompt, title, {kind}, {default});")
        # Cancel does not come back as an empty string: the variable is not a number
        # at all, and comparing it to "" ends the run with "left hand side of
        # expression is not a number". Ask what type came back instead.
        m.code("  answerType = GetType(answer);")
        m.code("  if (hslInteger.Compare(answerType) != 0 && "
               "hslFloat.Compare(answerType) != 0)")
        m.code(f'  {{ Trace("AGENT|CANCELLED|at={name}"); return; }}')
        m.code(f"  {name} = answer;")
    m.code("}")

    # 2. The same limits either way.
    for name, _, low, high, _, _ in MENU:
        m.code(f"if ({name} < {low} || {name} > {high}) "
               f'{{ Trace("AGENT|REFUSED|{name}=", {name}, "|allowed={low} to {high}"); return; }}')
    m.code('Trace("AGENT|MENU|plates=", plates, "|samples=", samples, '
           '"|volume=", volume, "|mix=", mix);')

    m.initialize()
    columns = -(-samples // 8)
    pattern = Dyn("pat", lambda col: first_n(min(samples - col * 8, 8)))
    for i, (src, dst) in enumerate(PLATES):
        with m.when(f"plates >= {i + 1}", taken=plates >= i + 1):
            m.code("columns = 0; left = samples;")
            m.code("while (left > 0) { columns = columns + 1; left = left - 8; }")
            with m.loop(f"col{i}", columns, bound="columns"):
                m.code(f"left = samples - col{i} * 8;")
                m.code("channels = left; if (channels > 8) { channels = 8; }")
                m.code('pat = "";')
                m.code('for (k = 0; k < 8; k++) { if (k < channels) { pat = pat + "1"; } '
                       'else { pat = pat + "0"; } }')
                m.tip_pickup(f"Tips1000_{i + 1}", pattern)
                m.aspirate(src, Dyn("volume", volume), pattern, position=f"col{i}*8+1",
                           mix_cycles="mix", mix_volume="volume")
                m.dispense(dst, Dyn("volume", volume), pattern, position=f"col{i}*8+1")
                m.tip_eject(pattern)
    return m


def main() -> int:
    if "--menus" in sys.argv:
        print(build(1, 8, 50.0, 0).write(METHOD_DIR), "- run this one by hand in VENUS")
        return 0
    bad = 0
    for case in CASES:
        m = build(**case)
        label = ("T06_Menus_p{plates}_s{samples}_v{volume:g}_m{mix}".format(**case))
        hsl = m.write(METHOD_DIR)
        (check_trace.EXPECTED / f"{label}.json").write_text(
            (check_trace.EXPECTED / "T06_Menus.json").read_text(encoding="utf-8"),
            encoding="utf-8")
        run = venusrun.run(hsl, inputs={"automated": 1, **case}, label=label)
        ok, problems = check_trace.check(label)
        print(f"{case}: {run['state']}, {'PASS' if ok else 'FAIL'}")
        for p in problems[:8]:
            print(f"    - {p}")
        bad += 0 if ok else 1
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
