"""Whole plate dilutions with the MCA96, into 96 or 384 well plates.

The tips are nested 200 uL ones: two stacks of 8 layers on Tecan's own carrier. Getting
a layer, and throwing its tips and empty wafer away, are two small scripts of their own
that any method on this deck can call. They share one variable, `tipSite`, counted from 1:
EVOware counts a site from 1 when a variable gives it, and from 0 when a number does.

The arm's own gripper takes the wafer to the waste, with the move EVOware already has for
this carrier. It does so with no tips on, which leaves the next layer ready.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .bridge import save_script
from .config import SCRIPT_SUBFOLDER, Config
from .factor import MIXES, TOTAL_UL, volumes
from .method import Question, ask, guarded, replay, set_var
from .plan import Transfer
from .report import in_words
from .runlog import _finished
from .script import read_selection, selection
from .worktable import EvoError, LabwareType, Placed, read_labware, well_name

VBS = Path(__file__).with_name("mca_volumes.vbs")
DECK, TIPS_ON, TIPS_OFF = "MCA-384-deck.esc", "MCA-nested-tips-on.esc", "MCA-nested-tips-off.esc"
TIP, CARRIER = "DiTi 200ul Nested MCA96", "DiTi Nest 2+W MCA96 200"
TIP_MIN, TIP_MAX = 2, 200                    # Cyrus: these tips are fine from 2 uL. The liquid class stops at 200.
BUFFER_CLASS, SAMPLE_CLASS = "Water free dispense", "Water wet contact"     # 2 uL does not fall off a tip by itself
NEST, WASTE_SITE, BOXES, PLATES = 8, 16, 16, 4

_EMPTY = ("", "")
_96, _384 = "96 Well Microplate", "384 Well Plate"
#: grid -> (carrier number in Carrier.cfg, its labware in order)
LAYOUT = {
    1: (5, [("DiTi 200ul Filter LiHa", "200uL DiTi 1"), ("DiTi 200ul Filter LiHa", "200uL DiTi 2"),
            ("DiTi 50ul CL Filter LiHa", "50uL DiTi")]),
    NEST: (287, [(TIP, f"MCA tips {'AB'[n % 2]} layer {n // 2 + 1}") for n in range(BOXES)]
           + [("DiTi Nested Waste", "MCA waste")] + [_EMPTY] * 7
           + [("Base Nested DiTi MCA96", "Stack base A"), ("Base Nested DiTi MCA96", "Stack base B"), _EMPTY]),
    16: (141, [("Trough 250ml MCA96", x) for x in ("Buffer", "Buffer 2", "Buffer 3")]),
    23: (96, [(_96, f"Sample Plate {n}") for n in (1, 2, 3)]),
    30: (96, [(_96, "Sample Plate 4"), (_96, "Middle Plate 1"), (_96, "Middle Plate 2")]),
    37: (96, [(_96, "Middle Plate 3"), (_96, "Middle Plate 4"), (_384, "Read Plate 384")]),
    44: (96, [(_96, f"Read Plate 96 {n}") for n in (1, 2, 3)]),
    51: (96, [(_96, "Read Plate 96 4"), (_384, "Read Plate 384 2"), (_384, "Read Plate 384 3")]),
}
PLACED = {label: Placed(label, kind, grid, site) for grid, (_, labs) in LAYOUT.items()
          for site, (kind, label) in enumerate(labs) if label}


def make_deck(config: Config) -> Path:
    """The deck as an empty script. EVOware's API checks and signs it."""
    folder = config.scripts / SCRIPT_SUBFOLDER
    folder.mkdir(exist_ok=True)
    if (folder / DECK).is_file():
        return folder / DECK
    lines = (config.database / "wt_templates" / "Empty.ewt").read_bytes().decode("latin-1").split("\r\n")
    at = lines.index("--{ CFG }--") + 2
    grids = len(lines[at].rstrip(";").split(";")) - 1
    end = at + 1
    for _ in range(grids):
        end += 1 if lines[end].split(";")[1] == "0" else 2
    ids, body = ["-1"] * grids, []
    for grid in range(grids):
        if grid not in LAYOUT:
            body.append("998;0;")
            continue
        ids[grid] = str(LAYOUT[grid][0])
        labs = LAYOUT[grid][1]
        body += [f"998;{len(labs)};" + "".join(f"{kind};" for kind, _ in labs), "998;" + "".join(f"{x};" for _, x in labs)]
    source = folder / "MCA-deck-unsigned.esc"
    last = next(i for i, x in enumerate(lines) if x == "--{ RPG }--") + 1
    source.write_bytes("\r\n".join([*lines[:at], "14;" + ";".join(ids) + ";", *body, *lines[end:last], ""]).encode("latin-1"))
    try:
        seen = set(save_script(config, f"{SCRIPT_SUBFOLDER}\\{source.name}", [], f"{SCRIPT_SUBFOLDER}\\{DECK}"))
    finally:
        source.unlink()
    if not {(p.grid, p.site, p.type, p.label) for p in PLACED.values()} <= seen:
        (folder / DECK).unlink(missing_ok=True)
        raise EvoError("EVOware did not accept the deck as it was laid out.")
    return folder / DECK


# ------------------------------------------------------------------ steps
def quadrant(n: int) -> list[int]:
    """Wells of a 384 plate the head reaches at once. 1 starts at A1, 2 at B1, 3 at A2, 4 at B2."""
    right, down = divmod(n - 1, 2)
    return [(2 * column + right) * 16 + 2 * row + down + 1 for column in range(12) for row in range(8)]


def _move(command: str, kinds: dict, label: str, volume: str, liquid: str, wells: list[int] | None = None, extra: str = "") -> str:
    place, kind = PLACED[label], kinds[PLACED[label].type]
    return (f'{command}("{liquid}",{volume},{place.grid},{place.site},"{selection(kind, wells or list(range(1, 97)))}",{extra}0,0);')


def tips_on_steps() -> list[str]:
    return ['Comment("Get the next layer of nested 200 uL tips. tipSite says which: 1, 3, 5.. stack A, 2, 4, 6.. stack B");',
            'IfThen("tipSite",2,"16");', 'UserPrompt("Both stacks of nested tips are used up. Load 8 new layers on each.",1,-1);',
            set_var("tipSite", 1), "Else();", "EndIf();", f"MCAGetDitis({NEST},tipSite,0.0,8,12,0,0);"]


def tips_off_steps() -> list[str]:
    return ['Comment("Drop the tips, throw their empty wafer away, and point tipSite at the next layer");',
            f"MCADropDitis({NEST},{WASTE_SITE},1,0,0,0);",
            f'MCATransferLabware("{NEST}","{NEST}",1,0,0,0,0,"","{TIP}","Narrow","","","{CARRIER}","","{CARRIER}",'
            f'"tipSite","(Not defined)","{WASTE_SITE + 1}",0);',
            set_var("tipSite", "tipSite+2"), 'IfThen("tipSite",0,"17");', 'Comment("Stack A is empty: go to stack B");',
            set_var("tipSite", 2), "Else();", "EndIf();"]


def _settings(spec: dict) -> dict:
    form = int(spec.get("format", 384))
    if form not in TOTAL_UL:
        raise EvoError("format must be 96 or 384.")
    given = spec.get("factor", 10)
    f = {"default": 10, "low": 10, "high": 1600, **(given if isinstance(given, dict) else {"default": given})}
    final = float(spec.get("total_ul", TOTAL_UL[form]))
    plates, box = int(spec.get("plates", 1)), int(spec.get("first_layer", 1))
    if not 1 <= plates <= PLATES or not 1 <= box <= BOXES:
        raise EvoError(f"This deck takes 1 to {PLATES} sample plates, and tip layers 1 to {BOXES}.")
    if not f["low"] <= f["default"] <= f["high"]:
        raise EvoError(f"The dilution factor {f['default']:g} is outside its own limits, {f['low']:g} to {f['high']:g}.")
    one = min(100.0, final / TIP_MIN)
    edges = {f["low"], f["default"], f["high"]} | ({one, one * 1.0001} if f["low"] <= one < f["high"] else set())
    for edge in edges:
        volumes(edge, final, one, (TIP_MIN, TIP_MAX), (TIP_MIN, TIP_MAX))
    return {"format": form, "factor": f, "final": final, "plates": plates, "box": box, "one": one}


def _dest(form: int, n: int) -> tuple[str, list[int]]:
    return ("Read Plate 384", quadrant(n)) if form == 384 else (f"Read Plate 96 {n}", list(range(1, 97)))


def dilution_steps(spec: dict, kinds: dict[str, LabwareType], folder: Path) -> list[str]:
    s = _settings(spec)
    asked = not spec.get("unattended")
    on, off = (f'Subroutine("{folder / x}",0);' for x in (TIPS_ON, TIPS_OFF))
    f = s["factor"]
    v = volumes(f["default"], s["final"], s["one"], (TIP_MIN, TIP_MAX), (TIP_MIN, TIP_MAX))
    text = (lambda t: t) if asked else (lambda t: "")
    where = "a quarter of one 384 plate each" if s["format"] == 384 else "a 96 well plate each"

    def each(blocks) -> list[str]:
        out = []
        for n, block in enumerate(blocks, 1):
            out += block if n == 1 else [f'IfThen("nPlates",2,"{n - 1}");', *block, "Else();", "EndIf();"]
        return out

    def fill(label, wells) -> list[str]:
        return [_move("MCAAspirate", kinds, "Buffer", "diluentUl", BUFFER_CLASS), _move("MCADispense", kinds, label, "diluentUl", BUFFER_CLASS, wells)]

    def leg(a, b, wells) -> list[str]:
        return [f'Comment("{a} to {b}, then mix");', on, _move("MCAAspirate", kinds, a, "sampleUl", SAMPLE_CLASS),
                _move("MCADispense", kinds, b, "sampleUl", SAMPLE_CLASS, wells),
                _move("MCAMix", kinds, b, "mixUl", SAMPLE_CLASS, wells, f"{MIXES},"), off]

    dests = [_dest(s["format"], n) for n in range(1, PLATES + 1)]
    used = ["Buffer", *(f"Sample Plate {n}" for n in range(1, PLATES + 1)), *(f"Middle Plate {n}" for n in range(1, PLATES + 1)),
            *dict.fromkeys(d for d, _ in dests)]
    places = "".join(f",{PLACED[x].grid},{PLACED[x].site}" for x in used)
    return ['Comment("Settings: every question is asked here, before anything moves");',
            ask(Question("dilFactor", float(f["default"]), text("Dilution factor"), f["low"], f["high"])),
            ask(Question("nPlates", s["plates"], text("Sample plates"), 1, PLATES)),
            ask(Question("firstLayer", s["box"], text("First full tip layer: 1-8 stack A, 9-16 stack B"), 1, BOXES)),
            'Comment("Base settings: total uL in each well, by plate format");',
            *(set_var(f"total{k}Ul", f"{s['final'] if k == s['format'] else usual:g}") for k, usual in TOTAL_UL.items()),
            set_var("finalUl", f"total{s['format']}Ul"),
            'Comment("What these tips can do");', set_var("tipMin", TIP_MIN), set_var("tipMax", TIP_MAX), set_var("oneStepMax", f"{s['one']:g}"),
            # EVOware checks a script before the VBScript has run, so these start at the values for the default answers.
            'Comment("Worked out by the script from the answers. These are the values for the defaults");',
            *(set_var(x, f"{v[x]:g}") for x in ("nSteps", "sampleUl", "diluentUl", "mixUl", "loads")), set_var("csvOk", 0),
            *guarded(folder / VBS.name, "an answer in the start-up menu was refused"),
            set_var("tipSite", "firstLayer*2-1"), 'IfThen("tipSite",2,"16");', set_var("tipSite", "tipSite-15"), "Else();", "EndIf();",
            f'Comment("Buffer, with one set of tips. Samples go to {where}");', on, 'BeginLoop("loads","load");',
            'IfThen("nSteps",0,"2");', *each(fill(f"Middle Plate {n}", None) for n in range(1, PLATES + 1)), "Else();", "EndIf();",
            *each(fill(*d) for d in dests), "EndLoop();", off,
            'Comment("Samples, with new tips for each plate and each step");',
            *each(['IfThen("nSteps",0,"2");', *leg(f"Sample Plate {n}", f"Middle Plate {n}", None), *leg(f"Middle Plate {n}", *d),
                   "Else();", *leg(f"Sample Plate {n}", *d), "EndIf();"] for n, d in enumerate(dests, 1)),
            f"Export(0,32,1,0,{len(used)}{places},1);"]


def wanted(spec: dict) -> dict:
    """What should move, worked out from the request and not from the steps."""
    s = _settings(spec)
    v = volumes(s["factor"]["default"], s["final"], s["one"], (TIP_MIN, TIP_MAX), (TIP_MIN, TIP_MAX))
    every, out, mixes = list(range(1, 97)), [], []
    for n in range(1, s["plates"] + 1):
        last = _dest(s["format"], n)
        for a, (b, wells) in ([(f"Sample Plate {n}", last)] if v["nSteps"] == 1 else
                              [(f"Sample Plate {n}", (f"Middle Plate {n}", every)), (f"Middle Plate {n}", last)]):
            out += [Transfer("Buffer", 0, b, w, v["diluentUl"]) for _ in range(v["loads"]) for w in wells]
            out += [Transfer(a, x, b, w, v["sampleUl"]) for x, w in zip(every, wells)]
            mixes += [(b, w, v["mixUl"], MIXES) for w in wells]
    return {"transfers": out, "mixes": mixes, "layers": 1 + s["plates"] * v["nSteps"], "first_layer": s["box"], "volumes": v}


def contents(steps: list[str], kinds: dict[str, LabwareType]) -> list[str]:
    """The script as a person would read it."""
    at, out = {(p.grid, p.site): p for p in PLACED.values()}, []
    for step in steps:
        name, _, rest = step.partition("(")
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest)]
        if name in ("MCAAspirate", "MCADispense", "MCAMix"):
            place = at[int(a[2]), int(a[3])]
            kind = kinds[place.type]
            first = "" if kind.is_trough else f", head's A1 on {well_name(min(read_selection(a[4], kind)), kind)}"
            step = f"{name[3:]} {a[1]} uL {'from' if name == 'MCAAspirate' else 'in' if name == 'MCAMix' else 'to'} {place.label}{first}" \
                   + (f", {a[5]} times" if name == "MCAMix" else "")
        elif name == "MCAGetDitis":
            step = "Get 96 tips from the layer tipSite says"
        elif name == "MCADropDitis":
            step = "Drop the 96 tips in the nested waste"
        elif name == "MCATransferLabware":
            step = "Move the empty wafer at tipSite to the nested waste, with the head's gripper"
        elif name == "UserPrompt":
            step = f"Ask the operator: {a[0]}"
        out.append(step)
    return in_words(out, None)


# ------------------------------------------------------------------ checking
def play(steps: list[str], folder: Path) -> list[str]:
    """The head's steps in the order they would run, with every variable worked out."""
    def stand_in(values: dict) -> None:
        values["csvOk"] = 0
        try:
            limits = (values["tipMin"], values["tipMax"])
            values.update(volumes(values["dilFactor"], values["finalUl"], values["oneStepMax"], limits, limits), csvOk=1)
        except EvoError:
            pass
    flat, stopped = replay(steps, None, {str(folder / VBS.name): stand_in},
                           {str(folder / TIPS_ON): tips_on_steps(), str(folder / TIPS_OFF): tips_off_steps()})
    if stopped:
        raise EvoError("The script stops itself.")
    return flat


def follow(flat: list[str], kinds: dict[str, LabwareType]) -> dict:
    """Follows 96 tips through the steps. Refuses a used layer, a covered one, or a tip that holds too little."""
    at = {(p.grid, p.site): p.label for p in PLACED.values()}
    held, on, gone, used, transfers, mixes = None, None, set(), [], [], []
    before: set[int] = set()              # layers the operator says were used up earlier
    for line in flat:
        name, rest = re.fullmatch(r"(\w+)\((.*)\);", line, re.S).groups()
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest)]
        if name in ("MCADropDitis", "MCAAspirate") and held and held[2] > 0.011:
            raise EvoError(f"{held[2]:g} uL from {held[0]} is left in the tips.")
        if name == "MCAGetDitis":
            on, held = int(a[1]) - 1, None                 # from the variable, so from 1
            above = set(range(on % 2, on, 2))
            if not used:
                before = above
            if on in used or above - gone - before:
                raise EvoError(f"Tip layer {at[NEST, on]} is used, or still covered.")
            used.append(on)
        elif name == "MCADropDitis":
            if on is None:
                raise EvoError("Tips are dropped but none are on.")
            on = None
        elif name == "MCATransferLabware":
            site = int(a[15]) - 1
            if on is not None or site not in used or site in gone:
                raise EvoError("A wafer is moved with tips on, or before its tips were used.")
            gone.add(site)
        else:
            if on is None:
                raise EvoError(f"{name} with no tips on.")
            label, volume = at[int(a[2]), int(a[3])], float(a[1])
            kind = kinds[PLACED[label].type]
            wells = read_selection(a[4], kind)
            if len(wells) != 96:
                raise EvoError(f"{name} on {label} does not use the whole head.")
            if name == "MCAAspirate":
                held = (label, [0] * 96 if kind.is_trough else wells, volume)
            elif name == "MCAMix":
                mixes += [(label, w, volume, int(a[5])) for w in wells]
            else:
                if held is None or volume > held[2] + 1e-6:
                    raise EvoError("The head dispenses more than it holds.")
                transfers += [Transfer(held[0], s, label, w, volume) for s, w in zip(held[1], wells)]
                held = (held[0], held[1], held[2] - volume)
    if on is not None or gone != set(used):
        raise EvoError("The script leaves tips on, or an empty wafer on the stack.")
    return {"transfers": transfers, "mixes": mixes, "layers": used}


def differences(want: dict, got: dict) -> list[str]:
    key = lambda t: (t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 2))
    a, b = Counter(map(key, want["transfers"])), Counter(map(key, got["transfers"]))
    m, n = (Counter((p, w, round(v, 2), t) for p, w, v, t in x["mixes"]) for x in (want, got))
    out = [f"missing: {k}" for k in list((a - b) + (m - n))[:5]] + [f"not asked for: {k}" for k in list((b - a) + (n - m))[:5]]
    start = want["first_layer"]
    layers = [(k - 1) * 2 if k <= 8 else (k - 9) * 2 + 1 for k in range(start, start + want["layers"])]
    if max(range(start, start + want["layers"])) <= BOXES and layers != got["layers"]:
        out.append(f"tip layers {got['layers']}, not {layers}")
    return out


_LINE = re.compile(r"MCA96: (Aspirate|Dispense|Mix) [\d.]+.l(?: +(\d+)x)? +(\d+), (\d+) (.+?) \[(\d+),(\d+)\]\s+([\d.]+).l \"([^\"]+)\"")


def read_log(path: Path) -> dict:
    """The head's moves as EVOware logged them. `first` is the back left well of the head."""
    text = path.read_text(encoding="cp1252", errors="replace")
    pattern = re.compile(_LINE.pattern + r"|MCA96: (Get|Drop) tips (.+?) \[(\d+),(\d+)\]|Transfer Labware '([^']+)' from Grid (\d+), Site (\d+)")
    out = []
    for m in pattern.finditer(text):
        g = m.groups()
        if g[0]:
            out.append((g[0], int(g[5]), int(g[6]) - 1, (int(g[2]), int(g[3])), float(g[7]), int(g[1] or 1), g[8]))
        elif g[9]:
            out.append((g[9], int(g[11]), int(g[12]) - 1))
        else:
            out.append(("Wafer", int(g[14]), int(g[15]) - 1))
    return {"moves": out, "finished": _finished(text.splitlines())}


def expected_log(flat: list[str], kinds: dict[str, LabwareType]) -> list[tuple]:
    """The same list, from the steps."""
    at, out = {(p.grid, p.site): p for p in PLACED.values()}, []
    for line in flat:
        name, rest = re.fullmatch(r"(\w+)\((.*)\);", line, re.S).groups()
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest)]
        if name in ("MCAGetDitis", "MCADropDitis"):
            out.append((name[3:].removesuffix("Ditis"), int(a[0]), int(a[1]) - (name == "MCAGetDitis")))
        elif name == "MCATransferLabware":
            out.append(("Wafer", int(a[0]), int(a[15]) - 1))
        else:
            place = at[int(a[2]), int(a[3])]
            kind = kinds[place.type]
            first = min(read_selection(a[4], kind)) - 1
            column, row = (0, 0) if kind.is_trough else divmod(first, kind.rows)
            out.append((name[3:], place.grid, place.site, (column + 1, row + 1), round(float(a[1]), 2),
                        int(a[5]) if name == "MCAMix" else 1, a[0]))
    return out


def check_log(spec: dict, path: Path, kinds: dict[str, LabwareType], folder: Path) -> tuple[int, list[str]]:
    """Every move of the head in EVOware's log of a run, in order, against the request."""
    want, flat = wanted(spec), play(dilution_steps({**spec, "unattended": True}, kinds, folder), folder)
    out = differences(want, follow(flat, kinds))
    expect, got = expected_log(flat, kinds), read_log(path)
    if not got["finished"]:
        out.append("the log has no end of script")
    if len(expect) != len(got["moves"]):
        out.append(f"{len(got['moves'])} moves in the log, not {len(expect)}")
    out += [f"move {n}: {b}, not {a}" for n, (a, b) in enumerate(zip(expect, got["moves"]), 1) if a != b]
    return len(got["moves"]), out


def check_reports(spec: dict, reports: list[dict]) -> list[str]:
    """EVOware's own report of every plate, well by well, against the request."""
    want = Counter((t.source, t.source_pos or None, t.dest, t.dest_pos, round(t.volume_ul, 2)) for t in wanted(spec)["transfers"])
    got = Counter((m["from"], None if m["from"].startswith("Buffer") else m["from_position"], r["labware"], m["position"],
                   round(m["volume_ul"], 2)) for r in reports for m in r["moves"] if m["volume_ul"] > 0)
    return [f"not in the reports: {k}" for k in (want - got).elements()] + [f"only in the reports: {k}" for k in (got - want).elements()]


def kinds_from(config: Config) -> dict[str, LabwareType]:
    return read_labware(config.database)
