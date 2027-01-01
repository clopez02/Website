"""Build the VENUS agent's practice worktable: VenusAgentPractice.lay + a deck map.

Reads only stock Hamilton files; writes only into the agent's own method folder.
Re-run any time to regenerate.

    python build_practice_deck.py

What this deck is built to expose, both found in simulation (lessons/00-practice-deck.md):

* The instrument configured on this PC is a VANTAGE, not a classic STAR, so the layout uses
  the Vantage deck `ML_STAR2.dck` and the Vantage universal waste block. A STAR waste block
  aborts Tip Eject with "Failed to get labware property 'VStar1000ulXShiftDistance'".
* Pipetting Arm 1 (the 8 x 1000 uL channels) travels X 225.2 to 1759.9 here, so carriers on
  low tracks are out of its reach even though the CO-RE 384 head reaches them. The carriers
  below sit at tracks 15 and 22.
* One 96-well plate at the REAR site of the plate carrier and one at the FRONT site, so the
  per-channel reach limits show up in a run instead of being guessed at (task 0 probes them).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hxcfg                                         # noqa: E402

HAM = Path(r"C:\Program Files (x86)\Hamilton")
LAB = HAM / "Labware"
OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else HAM / "Methods" / "VenusAgent"
OUT_NAME = "VenusAgentPractice"
MAP_NAME = "DeckMap"                 # the deck map written beside the layout

DECK = "ML_STAR2.dck"            # Vantage 1.3 m, 53 tracks, binary HxCfgFile
#: The Vantage waste block, copied whole from Hamilton's own Vantage maintenance layout.
#: It carries the CO-RE 384 head waste, without which analyze fails with
#: "Default waste for CO-RE 384 Head is missing".
WASTE_SOURCE = HAM / "Methods" / "VM" / "Maintenance_VOV.lay"
#: The 1000 uL channel tip waste inside that block; Tip Eject goes here.
WASTE_RACK_ID = "VStarWaste_16Pos_0001"

CLSID_CARRIER = "{77DF9B91-671E-4974-8380-38AD0B4E0D86}"
CLSID_RACK = "{8E1D6C02-F939-11D1-8D14-008029ED67EA}"

PLATE_CAR = r"ML_STAR\PLT_CAR_L5MD_A00.tml"
TIP_CAR = r"ML_STAR\TIP_CAR_480_HT_A00.tml"      # 5 racks of 96 x 1000 uL high-volume tips
TIPS_1000 = r"ML_STAR\HT_L.rck"                   # 96 x 1000 uL, 8 rows x 12 columns
PLATE_96 = r"CORNING-COSTAR\Cos_96_DW_1mL.rck"    # 96 deep well, 1 mL
TROUGH = r"NUNC\Nun_100ml_8C_Rgt_L.rck"           # 100 mL 8-channel reagent trough

CARRIERS = [
    {"id": "TIP_CAR_1", "file": TIP_CAR, "track": 15, "role": "tips",
     "sites": {1: "Tips1000_1", 2: "Tips1000_2", 3: "Tips1000_3",
               4: "Tips1000_4", 5: "Tips1000_5"},
     "racks": {s: TIPS_1000 for s in range(1, 6)}},
    # Plates at the two extremes on purpose; trough in the middle.
    {"id": "PLT_CAR_1", "file": PLATE_CAR, "track": 22, "role": "plate",
     "sites": {1: "PlateRear", 3: "Trough", 5: "PlateFront"},
     "racks": {1: PLATE_96, 3: TROUGH, 5: PLATE_96},
     "roles": {1: "plate/rear", 3: "reagent", 5: "plate/front"}},
    # A second pair, so "how many plates" in the start-up menu means something.
    {"id": "PLT_CAR_2", "file": PLATE_CAR, "track": 29, "role": "plate",
     "sites": {1: "PlateRear2", 5: "PlateFront2"},
     "racks": {1: PLATE_96, 5: PLATE_96},
     "roles": {1: "plate/rear", 5: "plate/front"}},
]


def track_site(track: int, span: int = 6) -> dict:
    """A deck track site. ML_STAR2.dck is binary, so this comes from the deck's own
    parameters (Start.X 32.5, Track.Dx 22.5, Y 63, Z 100); checked against the parsed
    deck for tracks 7, 15, 22, 48 and 49."""
    return {"Id": f"{span}T-{track}", "X": 32.5 + 22.5 * (track - 1), "Y": 63.0, "Z": 100.0}


def fmt(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


class Layout:
    def __init__(self) -> None:
        self.keys: dict[str, str] = {}
        self.n = 0
        self.seqs: list[tuple[str, list[tuple[str, str]]]] = []
        self.map: list[dict] = []

    def add_raw(self, entry: dict[str, str]) -> None:
        self.n += 1
        for k, v in entry.items():
            self.keys[f"Labware.{self.n}.{k}"] = v

    def add(self, lw_id: str, file: str, clsid: str, site_id: str, template: str,
            x: float, y: float, z: float, ztv: str, is_rack: bool) -> None:
        self.n += 1
        p = f"Labware.{self.n}."
        self.keys |= {
            p + "Angle": "0", p + "BarcodeCnt": "0", p + "Clsid": clsid,
            p + "DefSeqValid": "1" if is_rack else "0",
            p + "File": file.replace("\\", "\\\\"), p + "Id": lw_id, p + "Inst": "",
            p + "SiteId": site_id,
            p + "TForm.1.X": "1", p + "TForm.1.Y": "0", p + "TForm.1.Z": "0",
            p + "TForm.2.X": "0", p + "TForm.2.Y": "1", p + "TForm.2.Z": "0",
            p + "TForm.3.X": fmt(x), p + "TForm.3.Y": fmt(y), p + "TForm.3.Z": "1",
            p + "Template": template, p + "ZTrans": fmt(z), p + "ZTransValue": ztv,
        }
        if is_rack:
            self.keys[p + "IsCovered"] = "0"

    def text(self) -> str:
        keys = dict(self.keys)
        keys["Labware.Cnt"] = str(self.n)
        keys["PhoenixVersion"] = "4.2.1.6499"
        for i, (name, items) in enumerate(self.seqs, start=1):
            keys[f"Seq.{i}.Cnt"] = str(len(items))
            for j, (obj, pos) in enumerate(items, start=1):
                keys[f"Seq.{i}.Item.{j}.ObjId"] = obj
                keys[f"Seq.{i}.Item.{j}.PosId"] = pos
            keys[f"Seq.{i}.Name"] = name
            keys[f"Seq.{i}.ReadOnly"] = "0"
        keys["Seq.Cnt"] = str(len(self.seqs))
        keys |= {"Axis.X": "1", "Axis.Y": "1", "Axis.Z": "1", "Deck": DECK,
                 "DefaultWash": "Waste", "Instrument": "ML_STAR",
                 "UseGlobalTpl": "0", "dataVersion": "3"}
        body = ",\n".join(f'{k}, "{keys[k]}"' for k in sorted(keys))
        return ("HxCfgFile,3;\r\n\r\nConfigIsValid,Y;\r\n\r\nDataDef,DECKLAY,4,ML_STAR,\r\n{\r\n"
                + body.replace("\n", "\r\n") + "\r\n};\r\n\r\n"
                'DataDef,DEVICE,2,ML_STAR,\r\n{\r\nORGX, "0",\r\nORGY, "0",\r\nORGZ, "0",\r\n'
                'REG, "ML_STAR",\r\nROT, "0",\r\nTYPE, "1"\r\n};\r\n\r\n'
                'DataDef,RESOURCES,1,default,\r\n{\r\nCNT, "0"\r\n};\r\n\r\n'
                'DataDef,SYSTEM,1,default,\r\n{\r\nCNT, "0"\r\n};\r\n\r\n'
                'DataDef,SYSTEM,1,default,\r\n[\r\n"ML_STAR"\r\n];\r\n')


def build() -> Path:
    lay = Layout()

    # 1. Hamilton's own Vantage waste block, verbatim, including the 384 head waste.
    waste = hxcfg.read(WASTE_SOURCE)
    for entry in hxcfg.labware(waste):
        lay.add_raw({k: (v.replace("\\", "\\\\") if k == "File" else v)
                     for k, v in entry.items()})
        if entry["Id"] == WASTE_RACK_ID:
            lay.seqs.append(("Waste", [(entry["Id"], p)
                                       for p in hxcfg.positions(LAB / entry["File"])]))
            lay.map.append({"LabwareId": entry["Id"], "Carrier": "UniversalWaste",
                            "CarrierTrack": "", "CarrierSite": entry["SiteId"],
                            "Role": "tip waste (sequence Waste)", "Labware": entry["File"],
                            "X": entry["TForm.3.X"], "Y": entry["TForm.3.Y"],
                            "Z": entry["ZTrans"]})
    for i in range(1, int(waste.get("Seq.Cnt", "0")) + 1):
        items = [(waste[f"Seq.{i}.Item.{j}.ObjId"], waste[f"Seq.{i}.Item.{j}.PosId"])
                 for j in range(1, int(waste[f"Seq.{i}.Cnt"]) + 1)]
        lay.seqs.append((waste[f"Seq.{i}.Name"], items))

    # 2. The practice carriers.
    for car in CARRIERS:
        site = track_site(car["track"])
        lay.add(car["id"], car["file"], CLSID_CARRIER, site["Id"], "default",
                site["X"], site["Y"], site["Z"], "2", False)
        car_sites = hxcfg.sites(hxcfg.read(LAB / car["file"]))
        for s in sorted(car["sites"]):
            name = car["sites"][s]
            rck = car["racks"][s]
            cs = car_sites[str(s)]
            x, y, z = site["X"] + cs["X"], site["Y"] + cs["Y"], site["Z"] + cs["Z"]
            lay.add(name, rck, CLSID_RACK, str(s), car["id"], x, y, z, "1", True)
            lay.seqs.append((name, [(name, p) for p in hxcfg.positions(LAB / rck)]))
            lay.map.append({"LabwareId": name, "Carrier": car["id"],
                            "CarrierTrack": car["track"], "CarrierSite": s,
                            "Role": car.get("roles", {}).get(s, car["role"]),
                            "Labware": rck, "X": fmt(x), "Y": fmt(y), "Z": fmt(z)})

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{OUT_NAME}.lay"
    sys.path.insert(0, str(HAM / "PyBridge"))
    from venus_bridge.hsl_sign import sign_bytes      # noqa: PLC0415
    out.write_bytes(sign_bytes(lay.text().encode("cp1252"), "*"))

    with (OUT_DIR / f"{MAP_NAME}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lay.map[0]))
        w.writeheader()
        w.writerows(lay.map)
    (OUT_DIR / f"{MAP_NAME}.json").write_text(json.dumps(lay.map, indent=2), encoding="utf-8")
    print(f"Wrote {out} ({lay.n} labware, {len(lay.seqs)} sequences)")
    print("  sequences: " + ", ".join(n for n, _ in lay.seqs))
    return out


if __name__ == "__main__":
    build()
