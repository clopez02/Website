"""Whole plate dilutions with the MCA96, into 96 or 384 well plates.

Nested 200 uL tips save the most space, but every layer leaves an empty wafer on the next
one, and only a RoMa takes it to the waste (Cyrus). So nested tips need a RoMa that the
user has confirmed. Without one, the same method uses boxed tips. Without an answer, the
helper asks.

Getting 96 tips, and getting rid of them, are two small scripts of their own that any
method on the same deck can call. They share one variable with it, `tipNext`: the next full
layer, or box. EVOware counts a site from 1 when a variable gives it, and from 0 when a
number does.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from . import reader
from .bridge import save_script
from .config import SCRIPT_SUBFOLDER, Config
from .dilution import (BASE_DF, MAX_READS, MIN_UL, TOTAL_UL, each_read, math_steps, one_of, read_plates, reads_question, reads_steps,
                       settings, stop_if, volumes)
from .factor import MIXES
from .method import Question, replay, set_var
from .plan import Transfer
from .report import in_words
from .runlog import _finished
from .script import read_selection, selection
from .worktable import EvoError, LabwareType, Placed, checksum_ok, read_labware, well_name

TIP_MAX = 200                                # The liquid class stops here. Cyrus: these tips are fine from 2 uL.
BUFFER_CLASS, SAMPLE_CLASS = "Water free dispense", "Water wet contact"     # 2 uL does not fall off a tip by itself
PLATES = 4
NESTED, BOXED = "DiTi 200ul Nested MCA96", "DiTi 200ul SBS MCA96"

_EMPTY = ("", "")
_96, _384 = "96 Well Microplate", "384 Well Plate"
#: grid -> (carrier number in Carrier.cfg, its labware in order)
PLATES_AT = {
    2: (104, [("Washstation 2Grid Cleaner short", ""), ("Washstation 2Grid Waste", ""), ("Washstation 2Grid Cleaner long", ""),
              ("Trough 100ml", "BS1"), ("Trough 100ml", "BS2"), ("Trough 100ml", "BS3"),
              ("Washstation 2Grid DiTi Waste", "Waste"), _EMPTY]),       # an instrument with a LiHa will not start without it
    16: (141, [("Trough 250ml MCA96", x) for x in ("Buffer", "Buffer 2", "Buffer 3")]),
    22: (96, [(_96, f"Sample Plate {n}") for n in (1, 2, 3)]),
    28: (96, [(_96, "Sample Plate 4"), (_96, "Middle Plate 1"), (_96, "Middle Plate 2")]),
    34: (96, [(_96, "Middle Plate 3"), (_96, "Middle Plate 4"), (_384, "Read Plate 384")]),
    40: (96, [(_96, f"Read Plate 96 {n}") for n in (1, 2, 3)]),
    46: (96, [(_96, "Read Plate 96 4"), (_384, "Read Plate 384 2"), (_384, "Read Plate 384 3")]),
}


@dataclass(frozen=True)
class Tips:
    """One way of having 96 tips on the deck. `layout` holds only what the tips need."""
    kind: str
    name: str                       # of the labware
    unit: str
    count: int
    ask: str
    empty: str
    layout: dict

    @property
    def files(self) -> tuple[str, str, str]:
        return tuple(f"MCA-{self.kind}-{x}.esc" for x in ("deck", "tips-on", "tips-off"))

    def place(self, n: int) -> tuple[int, int]:
        """Grid and site, from 0, of layer or box n."""
        if self.kind == "nested":
            return NEST, (n - 1) % 8 * 3 + (n - 1) // 8
        return (9, n - 1) if n <= 2 else (52, n - 3) if n <= 6 else (58, n - 7)


NEST, NEST_CARRIER = 52, "DiTi Nest 3 Pos MCA96 200"
TIP_WASTE = (9, 2)                           # further left the head cannot reach
WAFER_WASTE, WAFER_CARRIER = (58, 10), "DiTi Nest 2+W LiHa 350"
KINDS = {
    "nested": Tips("nested", NESTED, "layer", 16, "First full tip layer: 1-8 stack A, 9-16 stack B",
                   "Both stacks of nested tips are used up. Load 8 new layers on each.", {
        9: (232, [_EMPTY, _EMPTY, ("DiTi SBS Waste", "MCA tip waste")]),
        52: (281, [(NESTED, f"MCA tips {'AB'[n % 3]} layer {n // 3 + 1}") if n % 3 < 2 else _EMPTY for n in range(24)]
            + [("Base Nested DiTi MCA96", "Stack base A"), ("Base Nested DiTi MCA96", "Stack base B"), _EMPTY]),
        58: (308, [_EMPTY] * 10 + [("DiTi Nested Waste LiHa", "Wafer waste")] + [_EMPTY] * 4)}),
    "boxed": Tips("boxed", BOXED, "box", 10, "First full tip box, 1-10",
                  "All 10 tip boxes are used up. Load 10 new boxes.", {
        9: (232, [(BOXED, "MCA tips box 1"), (BOXED, "MCA tips box 2"), ("DiTi SBS Waste", "MCA tip waste")]),
        52: (230, [(BOXED, f"MCA tips box {n}") for n in (3, 4, 5, 6)]),
        58: (230, [(BOXED, f"MCA tips box {n}") for n in (7, 8, 9, 10)])}),
}


def _placed(layout: dict) -> dict[str, Placed]:
    return {label: Placed(label, kind, grid, site) for grid, (_, labs) in layout.items()
            for site, (kind, label) in enumerate(labs) if label}


PLACED = _placed(PLATES_AT)


def missing(spec: dict) -> list[dict]:
    """What only the user can say about the deck. Asked, never assumed."""
    if spec.get("roma") in (True, False):
        return []
    return [{"field": "roma", "question": "Does this EVO have a RoMa that can reach the tips and the waste?",
             "why": "Nested tips leave an empty wafer after every 96, and only a RoMa can throw it away. "
                    "Without one the method uses boxed tips.", "suggestions": ["yes", "no"]}]


def tips_for(spec: dict) -> Tips:
    if missing(spec):
        raise EvoError("Still needed: roma. " + missing(spec)[0]["question"])
    kind = spec.get("tip_supply") or ("nested" if spec["roma"] else "boxed")
    if kind not in KINDS:
        raise EvoError("tip_supply must be nested or boxed.")
    if kind == "nested" and not spec["roma"]:
        raise EvoError("Nested tips need a RoMa to throw the empty wafers away, and this deck has none. Use boxed tips.")
    return KINDS[kind]


def make_deck(config: Config, tips: Tips, reads: bool = False) -> Path:
    """The deck as an empty script. EVOware's API checks and signs it."""
    folder, deck, layout = config.scripts / SCRIPT_SUBFOLDER, tips.files[0], {**PLATES_AT, **tips.layout}
    if reads:
        deck = deck.replace("-deck", "-sunrise-deck")
    folder.mkdir(exist_ok=True)
    if (folder / deck).is_file() and checksum_ok((folder / deck).read_bytes()):
        return folder / deck                    # a save that failed leaves an empty file behind
    lines = (config.database / "wt_templates" / "Empty.ewt").read_bytes().decode("latin-1").split("\r\n")
    at = lines.index("--{ CFG }--") + 2
    grids = len(lines[at].rstrip(";").split(";")) - 1
    end = at + 1
    for _ in range(grids):
        end += 1 if lines[end].split(";")[1] == "0" else 2
    ids, body = ["-1"] * grids, []
    for grid in range(grids):
        if grid not in layout:
            body.append("998;0;")
            continue
        ids[grid] = str(layout[grid][0])
        labs = layout[grid][1]
        body += [f"998;{len(labs)};" + "".join(f"{kind};" for kind, _ in labs), "998;" + "".join(f"{x};" for _, x in labs)]
    source = folder / "MCA-deck-unsigned.esc"
    last = next(i for i, x in enumerate(lines) if x == "--{ RPG }--") + 1
    after = lines[end:last]
    if reads:
        k = next((n for n in range(len(after)) if after[n:n + 3] == reader.NO_DEVICE), None)
        if k is None:
            raise EvoError("EVOware's empty worktable does not look as expected, so the reader was not added.")
        after[k:k + 3] = reader.DEVICE
    source.write_bytes("\r\n".join([*lines[:at], "14;" + ";".join(ids) + ";", *body, *after, ""]).encode("latin-1"))
    try:
        seen = set(save_script(config, f"{SCRIPT_SUBFOLDER}\\{source.name}", [], f"{SCRIPT_SUBFOLDER}\\{deck}"))
    except EvoError:
        (folder / deck).unlink(missing_ok=True)
        raise
    finally:
        source.unlink()
    if not {(p.grid, p.site, p.type, p.label) for p in _placed(layout).values()} <= seen:
        (folder / deck).unlink(missing_ok=True)
        raise EvoError("EVOware did not accept the deck as it was laid out.")
    return folder / deck


# ------------------------------------------------------------------ steps
def quadrant(n: int) -> list[int]:
    """Wells of a 384 plate the head reaches at once. 1 starts at A1, 2 at B1, 3 at A2, 4 at B2."""
    right, down = divmod(n - 1, 2)
    return [(2 * column + right) * 16 + 2 * row + down + 1 for column in range(12) for row in range(8)]


def _move(command: str, kinds: dict, label: str, volume: str, liquid: str, wells: list[int] | None = None, extra: str = "") -> str:
    place, kind = PLACED[label], kinds[PLACED[label].type]
    return (f'{command}("{liquid}",{volume},{place.grid},{place.site},"{selection(kind, wells or list(range(1, 97)))}",{extra}0,0);')


def tips_on_steps(tips: Tips) -> list[str]:
    get = lambda grid: f"MCAGetDitis({grid},tipSite,0.0,8,12,0,0);"
    out = [f'Comment("Get the next 96 tips. tipNext says which {tips.unit}, 1 to {tips.count}");',
           f'IfThen("tipNext",2,"{tips.count}");', f'UserPrompt("{tips.empty}",1,-1);', set_var("tipNext", 1), "Else();", "EndIf();"]
    if tips.kind == "nested":           # three positions on the carrier, layer 1 on top, the third not used
        return out + [set_var("tipSite", "tipNext*3-2"), 'IfThen("tipNext",2,"8");', set_var("tipSite", "tipNext*3-25"),
                      "Else();", "EndIf();", get(NEST)]
    return out + ['IfThen("tipNext",2,"6");', set_var("tipSite", "tipNext-6"), get(58), "Else();",
                  'IfThen("tipNext",2,"2");', set_var("tipSite", "tipNext-2"), get(52), "Else();",
                  set_var("tipSite", "tipNext"), get(9), "EndIf();", "EndIf();"]


def tips_off_steps(tips: Tips) -> list[str]:
    drop, on = f"MCADropDitis({TIP_WASTE[0]},{TIP_WASTE[1]},1,0,0,0);", set_var("tipNext", "tipNext+1")
    if tips.kind == "boxed":
        return ['Comment("Drop the tips, and point tipNext at the next box");', drop, on]
    return ['Comment("Drop the tips, have the RoMa throw their empty wafer away, and point tipNext at the next layer");', drop,
            f'Transfer_Rack("{NEST}","{WAFER_WASTE[0]}",1,0,0,0,0,"","{NESTED}","Narrow","","","{NEST_CARRIER}","","{WAFER_CARRIER}",'
            f'"tipSite","(Not defined)","{WAFER_WASTE[1] + 1}");', on]


def _settings(spec: dict) -> dict:
    tips, form = tips_for(spec), int(spec.get("format", 384))
    if form not in TOTAL_UL:
        raise EvoError("format must be 96 or 384.")
    given = spec.get("factor", 10)
    f = {"default": 10, "low": 10, "high": 1600, **(given if isinstance(given, dict) else {"default": given})}
    final = float(spec.get("total_ul", TOTAL_UL[form]))
    plates, box = int(spec.get("plates", 1)), int(spec.get("first_tips", 1))
    if not 1 <= plates <= PLATES or not 1 <= box <= tips.count:
        raise EvoError(f"This deck takes 1 to {PLATES} sample plates, and starts at tip {tips.unit} 1 to {tips.count}.")
    if not f["low"] <= f["default"] <= f["high"]:
        raise EvoError(f"The dilution factor {f['default']:g} is outside its own limits, {f['low']:g} to {f['high']:g}.")
    base, low = float(spec.get("base_df", BASE_DF)), float(spec.get("min_sample_ul", MIN_UL))
    if not MIN_UL <= low or final > TIP_MAX:
        raise EvoError(f"These tips do {MIN_UL} to {TIP_MAX} uL, and one load has to fill a well.")
    # The last step's sample only falls as the factor rises, so the ends of each stretch are enough.
    one = final / low
    for edge in {f["low"], f["default"], f["high"]} | ({one, one * 1.0001} if f["low"] <= one < f["high"] else set()):
        volumes(edge, final, base, low)
    reads, most = int(spec.get("reads", 1)), MAX_READS * PLATES if form == 384 else PLATES
    if not 1 <= reads <= MAX_READS or plates * reads > most:
        raise EvoError(f"Each sample plate can fill 1 to {MAX_READS} read plates, and this deck has {len(_pool(form, 1))} read plates.")
    volumes(f["default"], final, base, low, reads)
    return {"read_sec": reader.seconds({**spec, "format": form}), "reads": reads, "format": form, "factor": f, "final": final, "base": base, "low": low, "plates": plates, "box": box, "tips": tips}


def _pool(form: int, n: int) -> list[tuple[str, list[int]]]:
    """Plate and wells for the reads of sample plate n. Four sample plates share each 384 well plate."""
    if form == 384:
        return [(x, quadrant(n)) for x in ("Read Plate 384", "Read Plate 384 2", "Read Plate 384 3")]
    return [(f"Read Plate 96 {k}", list(range(1, 97))) for k in range(1, PLATES + 1)]


def _reads(form: int, n: int, block) -> list[str]:
    """In 96 well plates, sample plate 1 takes the first read plates and 2 the next. In a 384, every sample plate has its own quarter."""
    return each_read(1 if form == 384 else n, _pool(form, n), MAX_READS, block)


def _dests(form: int, n: int, reads: int) -> list[tuple[str, list[int]]]:
    return read_plates(1 if form == 384 else n, reads, _pool(form, n))


def reads_map(spec: dict) -> dict[str, list[str]]:
    """Sample plate -> its read plates. The same well on each of them is the same sample, to average."""
    s = _settings(spec)
    return {f"Sample Plate {n}": [d for d, _ in _dests(s["format"], n, s["reads"])] for n in range(1, s["plates"] + 1)}


def dilution_steps(spec: dict, kinds: dict[str, LabwareType], folder: Path, output: Path | None = None) -> list[str]:
    """`output`: where the reader's files go."""
    s = _settings(spec)
    asked = not spec.get("unattended")
    on, off = (f'Subroutine("{folder / x}",0);' for x in s["tips"].files[1:])
    f = s["factor"]
    text = (lambda t: t) if asked else (lambda t: "")
    where = "a quarter of one 384 plate each" if s["format"] == 384 else "a 96 well plate each"

    def each(blocks) -> list[str]:
        out = []
        for n, block in enumerate(blocks, 1):
            out += block if n == 1 else [f'IfThen("nPlates",2,"{n - 1}");', *block, "Else();", "EndIf();"]
        return out

    def fill(label, wells, volume) -> list[str]:
        return [_move("MCAAspirate", kinds, "Buffer", volume, BUFFER_CLASS), _move("MCADispense", kinds, label, volume, BUFFER_CLASS, wells)]

    def leg(a, b, wells, volume="volSampleR") -> list[str]:
        return [f'Comment("{a} to {b}, then mix");', on, _move("MCAAspirate", kinds, a, volume, SAMPLE_CLASS),
                _move("MCADispense", kinds, b, volume, SAMPLE_CLASS, wells),
                _move("MCAMix", kinds, b, "volMix", SAMPLE_CLASS, wells, f"{MIXES},"), off]

    def report(labels, last=False) -> str:
        """`last` also deletes EVOware's record of every move so far, on every plate."""
        return f"Export(0,32,{int(last)},0,{len(labels)}{''.join(f',{PLACED[x].grid},{PLACED[x].site}' for x in labels)},1);"

    def to_read(a, d, n) -> list[str]:
        """The last step into a read plate. With a reader, the plate goes there next."""
        return leg(a, *d) + ([report([d[0]]), *reader.swap(folder, int(d[0].split()[-1]), n)] if s["read_sec"] else [])

    form = s["format"]
    reading = ([Question("readSec", s["read_sec"], text("Read time, seconds"), reader.LOW, reader.HIGH)], reader.settings_steps(output or folder)) \
        if s["read_sec"] else ([], [])
    enough = [] if form == 384 else stop_if("nPlates*nReads", ">", PLATES, f"this deck has {PLATES} read plates")
    used = ["Buffer", *(f"Sample Plate {n}" for n in range(1, PLATES + 1)), *(f"Middle Plate {n}" for n in range(1, PLATES + 1)),
            *([] if s["read_sec"] else (d for d, _ in _pool(form, 1)))]       # EVOware forgets a plate's moves when it goes to the reader
    return [*settings(Question("dilutionFactor", float(f["default"]), text("Dilution factor"), f["low"], f["high"]),
                      [Question("nPlates", s["plates"], text("Sample plates"), 1, PLATES), replace(q := reads_question(s["reads"], MAX_READS), text=text(q.text)),
                       Question("firstTips", s["box"], text(s["tips"].ask), 1, s["tips"].count), *reading[0]],
                      s["format"], s["final"], s["base"], s["low"], TIP_MAX),
            *math_steps(), *stop_if("volTotalUV", ">", "volMax", "the total is more than one tip holds"), *reads_steps(MAX_READS),
            *one_of("nPlates", PLATES), *enough, *reading[1], set_var("tipNext", "firstTips"),
            f'Comment("Buffer, with one set of tips. Samples go to {where}");', on,
            'IfThen("nSteps",0,"2");', *each(fill(f"Middle Plate {n}", None, "volBufferInt") for n in range(1, PLATES + 1)), "Else();", "EndIf();",
            *each(_reads(form, n, lambda d: fill(*d, "volBufferR")) for n in range(1, PLATES + 1)), off,
            'Comment("Samples, with new tips for each plate, each step and each read plate");',
            *each(['IfThen("nSteps",0,"2");', *leg(f"Sample Plate {n}", f"Middle Plate {n}", None, "volSampleInt"),
                   *_reads(form, n, lambda d: to_read(f"Middle Plate {n}", d, n)), "Else();", *_reads(form, n, lambda d: to_read(f"Sample Plate {n}", d, n)),
                   "EndIf();"] for n in range(1, PLATES + 1)),
            *(['Comment("Bring the last plate back from the reader");', f'Subroutine("{folder / reader.FILES[1]}",0);'] if s["read_sec"] else []),
            report(used, last=True)]


def wanted(spec: dict) -> dict:
    """What should move, worked out from the request and not from the steps."""
    s = _settings(spec)
    v = volumes(s["factor"]["default"], s["final"], s["base"], s["low"], s["reads"])
    every, out, mixes = list(range(1, 97)), [], []
    for n in range(1, s["plates"] + 1):
        middle, last = (f"Middle Plate {n}", every), _dests(s["format"], n, s["reads"])
        first = [] if v["nSteps"] == 1 else [(f"Sample Plate {n}", *middle, "Int")]
        moves = [*first, *((middle[0] if first else f"Sample Plate {n}", *x, "R") for x in last)]
        for a, b, wells, x in moves:
            out += [Transfer("Buffer", 0, b, w, v[f"volBuffer{x}"]) for w in wells]
            out += [Transfer(a, k, b, w, v[f"volSample{x}"]) for k, w in zip(every, wells)]
            mixes += [(b, w, s["final"] / 2, MIXES) for w in wells]
    read = [d for ds in reads_map(spec).values() for d in ds] if s["read_sec"] else []
    return {"transfers": out, "mixes": mixes, "read": read, "tips": [s["tips"].place((s["box"] - 1 + n) % s["tips"].count + 1) for n in range(1 + s["plates"] * (v["nSteps"] - 1 + s["reads"]))],
            "supply": s["tips"], "volumes": v}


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
            step = "Get 96 tips from site tipSite of grid " + a[0]
        elif name == "MCADropDitis":
            step = "Drop the 96 tips in MCA tip waste"
        elif name == "Transfer_Rack":
            step = "RoMa: take the empty wafer at tipSite to Wafer waste" if a[0] == str(NEST) else \
                "RoMa: take the read plate to the reader" if a[14] == reader.CARRIER else "RoMa: bring the read plate back to its own place"
        elif name == "StartTimer":
            step = "Start the read (a timer stands in for it)"
        elif name == "FACTS":
            step = f"Reader: {a[1].split('_')[-1].lower()} the door"
        elif name == "WaitTimer":
            step = f"Wait until {a[1]} seconds after the read began"
        elif name == "UserPrompt":
            step = f"Ask the operator: {a[0]}"
        out.append(step)
    return in_words(out, None)


# ------------------------------------------------------------------ checking
def play(steps: list[str], folder: Path, tips: Tips) -> list[str]:
    """The head's steps in the order they would run, with every variable worked out."""
    flat, stopped = replay(steps, None, {str(folder / reader.MOCK_VBS.name): reader.stand_in},
                           {str(folder / tips.files[1]): tips_on_steps(tips), str(folder / tips.files[2]): tips_off_steps(tips), **reader.subs(folder)})
    if stopped:
        raise EvoError("The script stops itself.")
    return flat


def follow(flat: list[str], kinds: dict[str, LabwareType], supply: Tips) -> dict:
    """Follows 96 tips through the steps. Refuses used tips, a covered layer, or a tip that holds too little."""
    at = {(p.grid, p.site): p.label for p in PLACED.values()}
    there = {(p.grid, p.site): p.label for p in _placed(supply.layout).values() if p.type == supply.name}
    nested = supply.kind == "nested"
    held, on, gone, used, transfers, mixes = None, None, set(), [], [], []
    spent: set[tuple] = set()             # since the last reload
    before: set[tuple] = set()            # layers the operator says were used up earlier
    away, read, timer, is_open = None, set(), "", False   # the place of the plate in the reader, those that have been there, and its timer
    for line in flat:
        name, rest = re.fullmatch(r"(\w+)\((.*)\);", line, re.S).groups()
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest)]
        if name in ("MCADropDitis", "MCAAspirate") and held and held[2] > 0.011:
            raise EvoError(f"{held[2]:g} uL from {held[0]} is left in the tips.")
        if name == "MCAGetDitis":
            on, held = (int(a[0]), int(a[1]) - 1), None                 # from the variable, so from 1
            above = {(on[0], n) for n in range(on[1] % 3, on[1], 3)} if nested else set()
            if used and on == supply.place(1):    # all used up: the script has asked for new ones
                if nested and gone != spent:
                    raise EvoError("New tips are loaded on top of an empty wafer.")
                spent, gone, before = set(), set(), set()
            if not used:
                before = above
            if on not in there or on in spent or above - gone - before:
                raise EvoError(f"Tips at {there.get(on, on)} are used, still covered, or not there.")
            used.append(on)
            spent.add(on)
        elif name == "MCADropDitis":
            if on is None or (int(a[0]), int(a[1])) != TIP_WASTE:
                raise EvoError("Tips are dropped but none are on, or not into the waste.")
            on = None
        elif name == "FACTS":
            if line not in (reader.door("Open"), reader.door("Close")) or is_open == (line == reader.door("Open")):
                raise EvoError("The reader's door is opened or closed twice, or it is another step.")
            is_open = not is_open
        elif name in ("StartTimer", "WaitTimer"):
            if is_open or away is None or timer != ("" if name == "StartTimer" else "on"):
                raise EvoError("The read is started or waited for at the wrong moment.")
            timer = "on" if name == "StartTimer" else "done"
        elif name == "Transfer_Rack" and reader.is_move(a):
            a_, b_ = (int(a[0]), int(a[15]) - 1), (int(a[1]), int(a[17]) - 1)
            if on is not None or not is_open:
                raise EvoError("A plate goes to or from the reader with tips on, or with its door closed.")
            if b_ == (reader.GRID, reader.SITE):
                if away or a_ in read or not at.get(a_, "").startswith("Read Plate 96"):
                    raise EvoError("The reader is not empty, or gets a plate twice, or the wrong one.")
                away = a_
                read.add(a_)
            elif b_ != away or timer != "done":
                raise EvoError("A plate leaves the reader too early, or for another plate's place.")
            else:
                away, timer = None, ""
        elif name == "Transfer_Rack":
            site = int(a[0]), int(a[15]) - 1
            if on is not None or site not in spent or site in gone or (int(a[1]), int(a[17]) - 1) != WAFER_WASTE:
                raise EvoError("A wafer is moved with tips on, before its tips were used, or not to the waste.")
            gone.add(site)
        else:
            if on is None:
                raise EvoError(f"{name} with no tips on.")
            label, volume = at[int(a[2]), int(a[3])], float(a[1])
            if (int(a[2]), int(a[3])) in read:
                raise EvoError(f"{name} on {label} after it went to the reader.")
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
    if on is not None or (nested and gone != spent):
        raise EvoError("The script leaves tips on, or an empty wafer on the stack.")
    if away or is_open:
        raise EvoError("The script leaves a plate in the reader, or its door open.")
    return {"transfers": transfers, "mixes": mixes, "tips": used, "read": [at[x] for x in at if x in read]}


def differences(want: dict, got: dict) -> list[str]:
    key = lambda t: (t.source, t.source_pos, t.dest, t.dest_pos, round(t.volume_ul, 2))
    a, b = Counter(map(key, want["transfers"])), Counter(map(key, got["transfers"]))
    m, n = (Counter((p, w, round(v, 2), t) for p, w, v, t in x["mixes"]) for x in (want, got))
    out = [f"missing: {k}" for k in list((a - b) + (m - n))[:5]] + [f"not asked for: {k}" for k in list((b - a) + (n - m))[:5]]
    if set(want["read"]) != set(got["read"]):
        out.append(f"read: {got['read']}, not {want['read']}")
    if want["tips"] != got["tips"]:
        out.append(f"tips from {got['tips']}, not {want['tips']}")
    return out


_LINE = re.compile(r"MCA96: (Aspirate|Dispense|Mix) [\d.]+.l(?: +(\d+)x)? +(\d+), (\d+) (.+?) \[(\d+),(\d+)\]\s+([\d.]+).l \"([^\"]+)\"")


def read_log(path: Path) -> dict:
    """The head's moves as EVOware logged them. `first` is the back left well of the head."""
    text = path.read_text(encoding="cp1252", errors="replace")
    pattern = re.compile(_LINE.pattern + r"|MCA96: (Get|Drop) tips (.+?) \[(\d+),(\d+)\]|Transfer Labware '([^']+)' from Grid (\d+), Site (\d+) \([^)]*\) to Grid (\d+), Site (\d+) \([^)]*\)(?: with (\w+))?")
    out = []
    for m in pattern.finditer(text):
        g = m.groups()
        if g[0]:
            out.append((g[0], int(g[5]), int(g[6]) - 1, (int(g[2]), int(g[3])), float(g[7]), int(g[1] or 1), g[8]))
        elif g[9]:
            out.append((g[9], int(g[11]), int(g[12]) - 1))
        else:
            out.append(("Wafer", int(g[14]), int(g[15]) - 1, int(g[16]), int(g[17]) - 1, g[18] or "RoMa"))      # EVOware names the arm only when it is the head
    return {"moves": out, "finished": _finished(text.splitlines())}


def expected_log(flat: list[str], kinds: dict[str, LabwareType]) -> list[tuple]:
    """The same list, from the steps."""
    at, out = {(p.grid, p.site): p for p in PLACED.values()}, []
    for line in flat:
        name, rest = re.fullmatch(r"(\w+)\((.*)\);", line, re.S).groups()
        a = [x.strip('"') for x in re.findall(r'"[^"]*"|[^,]+', rest)]
        if name in ("MCAGetDitis", "MCADropDitis"):
            out.append((name[3:].removesuffix("Ditis"), int(a[0]), int(a[1]) - (name == "MCAGetDitis")))
        elif name == "Transfer_Rack":
            out.append(("Wafer", int(a[0]), int(a[15]) - 1, int(a[1]), int(a[17]) - 1, "RoMa"))
        elif name in ("StartTimer", "WaitTimer", "FACTS"):
            continue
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
    want = wanted(spec)
    flat = play(dilution_steps({**spec, "unattended": True}, kinds, folder), folder, want["supply"])
    out = differences(want, follow(flat, kinds, want["supply"]))
    expect, got = expected_log(flat, kinds), read_log(path)
    if not got["finished"]:
        out.append("the log has no end of script")
    if len(expect) != len(got["moves"]):
        out.append(f"{len(got['moves'])} moves in the log, not {len(expect)}")
    out += [f"move {n}: {b}, not {a}" for n, (a, b) in enumerate(zip(expect, got["moves"]), 1) if a != b]
    if want["read"]:
        homes = [(PLACED[x].grid, PLACED[x].site + 1) for x in want["read"]]
        out += reader.check_visits(reader.visits(path), homes, _settings(spec)["read_sec"])
    return len(got["moves"]), out


def check_reports(spec: dict, reports: list[dict]) -> list[str]:
    """EVOware's own report of every plate, well by well, against the request."""
    want = Counter((t.source, t.source_pos or None, t.dest, t.dest_pos, round(t.volume_ul, 2)) for t in wanted(spec)["transfers"])
    got = Counter((m["from"], None if m["from"].startswith("Buffer") else m["from_position"], r["labware"], m["position"],
                   round(m["volume_ul"], 2)) for r in reports for m in r["moves"] if m["volume_ul"] > 0)
    return [f"not in the reports: {k}" for k in (want - got).elements()] + [f"only in the reports: {k}" for k in (got - want).elements()]


def kinds_from(config: Config) -> dict[str, LabwareType]:
    return read_labware(config.database)
