"""Native scripts made of parts, with every question asked in one menu at the start.

A part (normalize from a CSV, serial dilution, stamp) is a list of steps that
only uses variables. One part becomes one script. Several become one script each,
called as subroutines by a parent that asks the questions: EVOware shares
variables between a script and its subroutines (help 14.3.3).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .csvscript import VBS, limits, read_csv
from .plan import Plan, Transfer
from .script import AIR_GAP, AIR_SPEED, read_selection, selection
from .worktable import EvoError

EVEN_VBS = Path(__file__).with_name("even_volumes.vbs")
ROWS = [f"v{n}" for n in range(1, 9)]


@dataclass
class Question:
    name: str
    default: float | str
    text: str = ""                          # empty: set, not asked
    low: float = 0
    high: float = 0


@dataclass
class Part:
    title: str
    questions: list[Question]
    steps: list[str]
    transfers: list[Transfer] = field(default_factory=list)
    tips: int = 0
    mixes: list = field(default_factory=list)          # (plate, well, uL, times)
    reads: dict = field(default_factory=dict)          # sample plate -> its read plates, to average


def set_var(name: str, value: object) -> str:
    return f'Variable({name},"{value}",0,"",0,1.000000,10.000000,0,2,0,0);'


def ask(q: Question) -> str:
    if isinstance(q.default, str):
        return f'Variable({q.name},"{q.default}",0,"",0,1.000000,10.000000,1,2,0,0);'
    if not q.text:
        return set_var(q.name, f"{q.default:g}")
    return f'Variable({q.name},"{q.default:g}",1,"{q.text}",1,{q.low:.6f},{q.high:.6f},0,2,1,1);'   # the last 1 is "ask at script start"


def move(plan: Plan, command: str, label: str, volumes: list[str], first: int = 1, loop: str = "", extra: str = "") -> str:
    place, kind = plan.placed[label], plan.kind(label)
    if kind.is_trough:
        first, loop = 1, ""
    options = f'1,"{loop}",0,1' if loop else "0"
    return (f'{command}(255,"{plan.liquid_class}",{",".join(chr(34) + v + chr(34) for v in volumes)}{",0" * 4},'
            f'{place.grid},{place.site},1,"{selection(kind, list(range(first, first + 8)))}",{extra}{options},0);')


def tips_on(plan: Plan) -> str:
    return f'GetDITI2(255,"{plan.tip_type}",0,0,{AIR_GAP},{AIR_SPEED});'


def tips_off(plan: Plan) -> str:
    waste = plan.placed[plan.waste]
    return f"DropDITI(255,{waste.grid},{waste.site},{AIR_GAP},{AIR_SPEED},0);"


def guarded(vbs: Path, why: str) -> list[str]:
    """EVOware carries on after a VBScript error, so the script has to stop itself."""
    return [f'Execute_VBscript("{vbs}",0);', 'IfThen("csvOk",0,"1");', "Else();", f'Comment("Stopped: {why}");',
            "EndScript(3);", "EndIf();"]


def by_column(plan: Plan, source: str, dest: str, vbs: Path, loop: str, why: str) -> list[str]:
    return [f'BeginLoop("nCols","{loop}");', set_var("column", "column+1"), *guarded(vbs, why), tips_on(plan),
            move(plan, "Aspirate", source, ROWS, loop=loop), move(plan, "Dispense", dest, ROWS, loop=loop),
            tips_off(plan), "EndLoop();"]


def reset() -> list[str]:
    return [set_var("column", 0), set_var("nCols", 1), set_var("csvOk", 0), *(set_var(v, 0) for v in ROWS)]


def normalize(plan: Plan, source: str, dest: str, csv_path: Path, rows: list[dict], samples: int, vbs: Path,
              asked: bool = True) -> Part:
    low, high = limits(plan)
    why = "the volume file was refused"
    return Part(
        f"Normalize {dest} from a CSV",
        [Question("csvPath", str(csv_path)),
         Question("nSamples", samples, "Samples" if asked else "", 1, 96),
         Question("minUl", low), Question("maxUl", high)],
        [*reset(), 'Comment("Check the whole file before a tip is picked up");', *guarded(vbs, why),
         f'Comment("Add {source} to {dest}, one column at a time");',
         *by_column(plan, source, dest, vbs, "normalize", why)],
        [Transfer(source, 0, dest, r["dest_well"], r["volume_ul"]) for r in rows], -(-samples // 8) * 8)


def dilute(plan: Plan, diluent: str, plate: str, columns: int, transfer_ul: float, diluent_ul: float) -> Part:
    low, high = limits(plan)
    out = [Transfer(diluent, 0, plate, 8 * c + r, diluent_ul) for c in range(1, columns) for r in range(1, 9)]
    out += [Transfer(plate, 8 * (c - 1) + r, plate, 8 * c + r, transfer_ul) for c in range(1, columns) for r in range(1, 9)]
    return Part(
        f"Serial dilution along {plate}",
        [Question("dilCols", columns, "Dilution columns, all", 2, 12),
         Question("dilTransferUl", transfer_ul, "Dilution: carry over uL", low, high),
         Question("dilDiluentUl", diluent_ul, "Dilution: diluent uL", low, high)],
        [f'Comment("Diluent first, with one set of tips: {diluent} to {plate}");', tips_on(plan),
         'BeginLoop("dilCols-1","diluent");',
         move(plan, "Aspirate", diluent, ["dilDiluentUl"] * 8),
         move(plan, "Dispense", plate, ["dilDiluentUl"] * 8, first=9, loop="diluent"),
         "EndLoop();", tips_off(plan),
         'Comment("Then carry each column to the next, mix, and change tips");',
         'BeginLoop("dilCols-1","dilute");', tips_on(plan),
         move(plan, "Aspirate", plate, ["dilTransferUl"] * 8, loop="dilute"),
         move(plan, "Dispense", plate, ["dilTransferUl"] * 8, first=9, loop="dilute"),
         move(plan, "Mix", plate, ["dilTransferUl"] * 8, first=9, loop="dilute", extra="3,"),
         tips_off(plan), "EndLoop();"],
        out, 8 + 8 * (columns - 1),
        [(plate, 8 * c + r, transfer_ul, 3) for c in range(1, columns) for r in range(1, 9)])


def stamp(plan: Plan, source: str, dests: list[str], samples: int, volume_ul: float, plates: int, vbs: Path,
          columns_from_dilution: bool = False) -> Part:
    low, high = limits(plan)
    questions = [] if columns_from_dilution else [
        Question("nSamples", samples, "Samples", 1, 96)]
    questions += [Question("volUl", volume_ul, "Stamp: uL per well", low, high),
                  Question("nPlates", plates, "Stamp: plates", 1, len(dests))]
    steps = [set_var("nSamples", "dilCols*8")] if columns_from_dilution else []
    why = "the sample count was refused"
    for n, dest in enumerate(dests, 1):
        block = [f'Comment("Plate {n}: {source} to {dest}");', *reset(), *guarded(vbs, why),
                 *by_column(plan, source, dest, vbs, f"stamp{n}", why)]
        steps += block if n == 1 else [f'IfThen("nPlates",2,"{n - 1}");', *block, "Else();", "EndIf();"]
    return Part(f"Stamp {source}", questions, steps,
                [Transfer(source, w, d, w, volume_ul) for d in dests[:plates] for w in range(1, samples + 1)],
                -(-samples // 8) * 8 * plates)


def build(spec: dict, plan: Plan, folder: Path) -> list[Part]:
    """The parts a request asks for. `folder` is where the VBScripts are kept."""
    from .factor import dilute_samples
    from .split import split_fill
    parts, diluted = [], None
    for n, p in enumerate(spec["parts"], 1):
        kind = p.get("do")
        need = {"normalize": ("csv", "source", "dest"),
                "dilute": ("plate", "diluent", "columns", "transfer_ul", "diluent_ul"),
                "dilute_samples": ("diluent", "factor", "plates"),
                "stamp": ("source", "dests", "volume_ul"),
                "split": ("csv", "source", "dest", "well_max_ul")}.get(kind)
        if need is None:
            raise EvoError(f"Part {n}: 'do' must be normalize, split, dilute, dilute_samples or stamp.")
        gaps = [k for k in need if not p.get(k)]
        if gaps:
            raise EvoError(f"Part {n} ({kind}) still needs: {', '.join(gaps)}.")
        sets = p["plates"] if kind == "dilute_samples" else []
        if any(not isinstance(x, dict) or not all(x.get(k) for k in ("source", "middle", "dest")) for x in sets):
            raise EvoError(f"Part {n}: each plate needs a source, a middle and a dest.")
        trio = [x[k] for x in sets for k in ("source", "middle", "dest")]
        pool = p.get("read_plates") or [] if kind == "dilute_samples" else []
        trio += [x for x in pool if x not in [y["dest"] for y in sets]]
        if len(set(trio)) != len(trio) or len(set(pool)) != len(pool):
            raise EvoError(f"Part {n}: a plate is used twice.")
        for label in [p.get("source"), p.get("dest"), p.get("plate"), p.get("diluent"), *p.get("dests", []), *trio]:
            if label and label not in plan.placed:
                raise EvoError(f"Part {n}: there is no {label!r} on the worktable.")
        plates = [p.get("dest"), p.get("plate"), *p.get("dests", []), p["source"] if kind == "stamp" else None, *trio]
        if any(x and (plan.kind(x).columns, plan.kind(x).rows) != (12, 8) for x in plates):
            raise EvoError(f"Part {n} works on 96 well plates only.")
        if kind == "normalize":
            path = Path(p["csv"]).resolve()
            samples, rows = read_csv(path, p.get("samples"), plan.kind(p["dest"]))
            parts.append(normalize(plan, p["source"], p["dest"], path, rows, samples, folder / VBS.name,
                                   p.get("ask_samples", True)))
        elif kind == "split":
            parts.append(split_fill(plan, p, folder, p.get("ask_samples", True)))
        elif kind == "dilute_samples":
            parts.append(dilute_samples(plan, p, folder))
        elif kind == "dilute":
            diluted = int(p["columns"])
            parts.append(dilute(plan, p["diluent"], p["plate"], diluted, float(p["transfer_ul"]), float(p["diluent_ul"])))
        else:
            follow = bool(p.get("columns_from_dilution"))
            if follow and not diluted:
                raise EvoError(f"Part {n} follows a dilution, but there is none before it.")
            parts.append(stamp(plan, p["source"], list(p["dests"]), diluted * 8 if follow else int(p.get("samples", 96)),
                               float(p["volume_ul"]), int(p.get("plates", 1)), folder / EVEN_VBS.name, follow))
        for q in parts[-1].questions:
            if q.text and not q.low <= q.default <= q.high:
                raise EvoError(f"Part {n}: {q.name} is {q.default:g}, outside {q.low:g} to {q.high:g}.")
            if spec.get("unattended"):      # started through the API, with nobody there to answer
                q.text = ""
    return parts


def stand_ins(folder: Path, parts: list[Part], plan: Plan) -> dict:
    """Python versions of the VBScripts, for `replay`."""
    def even(values: dict) -> None:
        total, column = round(values["nSamples"]), round(values["column"])
        if column == 0:
            values["nCols"] = (total + 7) // 8
        for r in range(1, 9):
            values[f"v{r}"] = values["volUl"] if column and (column - 1) * 8 + r <= total else 0
        values["csvOk"] = 1

    def from_csv(values: dict) -> None:
        values.update({v: 0 for v in ROWS}, csvOk=0)
        dest = next(p for p in plan.placed.values() if (plan.kind(p.label).columns, plan.kind(p.label).rows) == (12, 8))
        total, column = round(values["nSamples"]), round(values["column"])
        try:
            rows = {r["dest_well"]: r["volume_ul"] for r in read_csv(Path(values["csvPath"]), total, plan.kind(dest.label))[1]}
        except EvoError:
            return
        if any(not values["minUl"] <= v <= values["maxUl"] for v in rows.values()):
            return
        if column == 0:
            values["nCols"] = (total + 7) // 8
        else:
            values.update({f"v{r}": rows.get((column - 1) * 8 + r, 0) for r in range(1, 9)})
        values["csvOk"] = 1

    from .factor import FACTOR_VBS, stand_in
    from .split import SPLIT_VBS, stand_in as split

    def split_csv(values: dict) -> None:
        split(values, next(k for k in map(plan.kind, plan.placed) if (k.columns, k.rows) == (12, 8)))
    return {str(folder / SPLIT_VBS.name): split_csv, str(folder / FACTOR_VBS.name): stand_in, str(folder / EVEN_VBS.name): even, str(folder / VBS.name): from_csv}


def questions(parts: list[Part]) -> list[str]:
    """Each question once, at the start, however many parts use the answer."""
    seen: dict[str, Question] = {}
    for part in parts:
        for q in part.questions:
            seen.setdefault(q.name, q)
    return ['Comment("Settings: every question is asked here, before anything moves");', *map(ask, seen.values())]


def one_script(parts: list[Part]) -> list[str]:
    return questions(parts) + [s for p in parts for s in (f'Comment("{p.title}");', *p.steps)]


def parent(parts: list[Part], files: list[Path]) -> list[str]:
    """A refused part ends only its own subroutine, so the parent looks at csvOk as well."""
    out = [*questions(parts), set_var("csvOk", 1)]
    for part, file in zip(parts, files):
        out += [f'Comment("{part.title}");', f'Subroutine("{file}",0);',
                'IfThen("csvOk",0,"1");', "Else();", 'Comment("Stopped: a part was refused");', "EndScript(3);", "EndIf();"]
    return out


# ------------------------------------------------------------------ replaying
class Stopped(Exception):
    pass


def replay(steps: list[str], plan: Plan, vbs: dict, subs: dict[str, list[str]], answers: dict | None = None) -> tuple[list[str], bool]:
    """Every pipetting step in the order it would run, with loops and variables worked out.

    `vbs` maps a script path to a Python stand-in, `answers` replaces the defaults
    of asked questions. Returns the steps, and whether the script ended itself.

    EVOware's SAMPLE_CNT works as it did in five probe runs on 2026-12-30: while it is 0 or
    more, a step uses no more tips than it says, and every End Loop takes off the tips used
    since the last one (dropping tips is not using them) and ends that loop when nothing is
    left. -1 switches it off."""
    values: dict[str, float | str] = {}
    out: list[str] = []
    answers = answers or {}
    in_use: set[int] = set()                     # tips since the last End Loop

    def tips(mask: str, counts: bool = True) -> int:
        """The tips a step uses, as a mask, after SAMPLE_CNT has had its say."""
        found = [t for t in range(8) if int(mask) >> t & 1]
        left = values.get("SAMPLE_CNT", -1)
        found = found[:round(left)] if left > 0 else found
        in_use.update(found if counts else ())
        return sum(1 << t for t in found)

    def number(text: str) -> float:
        names = re.findall(r"[A-Za-z_]\w*", text)
        if not re.fullmatch(r"[\w+\-*/(). ]+", text):
            raise EvoError(f"Expression {text!r} is not one this helper writes.")
        for n in names:
            if n not in values:
                raise EvoError(f"Variable {n} is used before it is set.")
        return float(eval(text, {"__builtins__": {}}, values))    # noqa: S307, only our own steps, checked above

    def args(line: str) -> tuple[str, list[str]]:
        m = re.fullmatch(r"(\w+)\((.*)\);", line, re.S)
        if not m:
            raise EvoError(f"Not a script step: {line[:60]!r}")
        return m[1], re.findall(r'"[^"]*"|[^,]+', m[2])

    def end_of(block: list[str], at: int, opens: tuple, closes: str) -> int:
        depth, i = 1, at
        while depth:
            i += 1
            if i == len(block):
                raise EvoError(f"{block[at][:40]} is never closed.")
            depth += block[i].startswith(opens) - block[i].startswith(closes)
        return i

    def run(block: list[str], turns: dict[str, int]) -> None:
        i = 0
        while i < len(block):
            name, raw = args(block[i]) if not re.fullmatch(r"\w+\(\);", block[i]) else (block[i][:-3], [])
            a = [x.strip('"') for x in raw]
            if name == "Variable":
                if a[0] in answers and a[2] == "1":
                    low, high = float(a[5]), float(a[6])
                    if not low <= float(answers[a[0]]) <= high:
                        raise Stopped(f"{a[0]} is refused")
                    values[a[0]] = float(answers[a[0]])
                else:
                    values[a[0]] = a[1] if a[7] == "1" else number(a[1])
            elif name == "BeginLoop":
                end = end_of(block, i, ("BeginLoop(",), "EndLoop(")
                for turn in range(round(number(a[0]))):
                    run(block[i + 1:end], {**turns, a[1]: turn})
                    if values.get("SAMPLE_CNT", -1) >= 0:
                        values["SAMPLE_CNT"] = max(0, values["SAMPLE_CNT"] - len(in_use))
                    in_use.clear()
                    if values.get("SAMPLE_CNT", -1) == 0:
                        break
                i = end
            elif name == "IfThen":
                end = end_of(block, i, ("IfThen(",), "EndIf(")
                depth, other = 0, None
                for k in range(i + 1, end):
                    depth += block[k].startswith("IfThen(") - block[k].startswith("EndIf(")
                    if not depth and block[k] == "Else();":
                        other = k
                if other is None:
                    raise EvoError("If-Then without Else.")
                left, right = number(a[0]), number(a[2])
                yes = {"0": left == right, "1": left != right, "2": left > right, "3": left < right}[a[1]]
                run(block[i + 1:other] if yes else block[other + 1:end], turns)
                i = end
            elif name == "Execute_VBscript":
                vbs[a[0]](values)
            elif name == "Subroutine":
                try:
                    run(subs[a[0]], {})
                except Stopped:
                    if values.get("csvOk") == 1:
                        raise
            elif name == "EndScript":
                raise Stopped("the script ended itself")
            elif name in ("Aspirate", "Dispense", "Mix"):
                label = next(p.label for p in plan.placed.values() if (p.grid, p.site) == (int(a[14]), int(a[15])))
                kind, at = plan.kind(label), 19 if name == "Mix" else 18
                wells = read_selection(a[17], kind)
                for k in range(int(a[at])):
                    loop, _, by = a[at + 1 + 3 * k:at + 4 + 3 * k]
                    wells = [w + turns[loop] * int(by) * kind.rows for w in wells]
                mask = tips(a[0])
                on = [t for t in range(8) if mask >> t & 1]
                raw[0], wells = str(mask), wells[:len(on)]
                raw[2:10] = [f'"{round(number(v), 3):.8g}"' if t in on else "0" for t, v in enumerate(a[2:10])]
                raw[17] = f'"{selection(kind, wells)}"'
                out.append(f"{name}({','.join(raw[:18] + (raw[18:19] if name == 'Mix' else []))},0,0);")
            elif name in ("StartTimer", "FACTS"):
                out.append(block[i])
            elif name.startswith("MCA") or name in ("Transfer_Rack", "WaitTimer"):   # the 96-channel head and the RoMa: see mca.py
                at = {"MCAGetDitis": [1], "MCADropDitis": [], "Transfer_Rack": [0, 1, 15, 17]}.get(name, [1])
                for k in at:
                    raw[k] = f"{number(a[k]):g}"
                out.append(f"{name}({','.join(raw)});")
            elif name in ("GetDITI2", "DropDITI"):
                out.append(f"{name}({','.join([str(tips(a[0], name != "DropDITI")), *raw[1:]])});")
            elif name not in ("Comment", "Else", "EndIf", "Export", "UserPrompt"):
                raise EvoError(f"{name} is not a step this helper writes.")
            i += 1

    try:
        run(steps, {})
    except Stopped:
        return out, True
    return out, False
