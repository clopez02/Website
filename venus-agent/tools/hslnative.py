"""Build a VENUS method the Method Editor can open, edit and save.

Three files have to agree, and this writes all three:

* ``.hsl``  the code and the order of the steps, one marker block per step.
            This is what the editor reads.
* ``.stp``  the instrument steps' parameters, one block per step guid.
* ``.med``  the diagram, and the general steps' parameters.

Step blocks are not invented. Hamilton's SmartStep library holds a real block
for each 1000 uL channel step, so a step here is a copy of one with its guid
and its values replaced: most parameter names in these files are numbers like
``-534183924`` and only a real step knows its defaults. The library's blocks
bind every value to a SmartStep variable; this fills in literals instead and
rewrites the Variables group to the one mapping VENUS still needs, from deck
sequence to parameter.

See `lessons/01-editor-native.md` for how this was worked out.
"""
from __future__ import annotations

import re
import sys
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path

import hxtext

HAM = Path(r"C:\Program Files (x86)\Hamilton")
SMART = HAM / "Library" / "SmartStepCustomizedErrorHandling" / "SmartStepCustomErrorHandling.stp"
SCAFFOLD = HAM / "Bin" / "WebAPI" / "Samples" / "Angular" / "web-server" / "methods" / "dialog-test-method.med"

# step name -> (CLSID in the .hsl marker, the block to copy out of the library)
STEP = {
    "Initialize": ("1C0C0CB0-7C87-11D3-AD83-0004ACB1DCB2", "3031f0ec_1b30_44b1_a51311c635a70b15"),
    "TipPickUp":  ("541143FA-7FA2-11D3-AD85-0004ACB1DCB2", "9887f046_a77e_4576_b38d649f3525df55"),
    "Aspirate":   ("541143F5-7FA2-11D3-AD85-0004ACB1DCB2", "13b57d16_5c0d_44c6_be110866326db182"),
    "Dispense":   ("541143F8-7FA2-11D3-AD85-0004ACB1DCB2", "557ae8a2_7fa4_4fd3_a14aa8bd5c4e6295"),
    "TipEject":   ("541143FC-7FA2-11D3-AD85-0004ACB1DCB2", "dca2e4a9_b507_482b_9e41838ddcb08e5b"),
}

# Steps the SmartStep library has no block for: the CO-RE 384 head and the
# iSWAP. VENUS wrote these itself in Demo_Movements, with literals already in
# place, so a step here is that block with its guid and its labware swapped.
DEMO = HAM / "Methods" / "VenusAgent" / "T01_Native" / "Demo_Movements.stp"
STEP_DEMO = {
    "Head384TipPickUp": ("BAE15959-BFAF-451b-AEBC-25AE7E04EB82", "331b29f9_d319_4266_89ec86aee3fc900a"),
    "Head384Aspirate":  ("149227F1-42F6-45d3-A8D9-5B97230BA8FF", "5f1eab6d_20b8_47c9_99c47bfc231f6061"),
    "Head384Dispense":  ("A755BA24-6FEB-4031-A672-BF3D7FC150C5", "553d1817_831b_4b90_95b149ec005a08a2"),
    "Head384TipEject":  ("F80572BC-ED64-4dc5-8D51-2BB7EA308DCD", "883e66e2_51fd_421f_b2c24bb94d6308e9"),
    "iSWAPTransport":   ("8A76E9A2-8053-4a32-B36F-AD9556B09C99", "62392c15_b373_4200_81d4240f7e979b13"),
}

# the 384 head names its volume with the same ids the channels use
VOLUME_KEY_384 = {"Head384Aspirate": "5-534183924", "Head384Dispense": "5-534183908"}
VOLUME_GROUP_384 = "-534183935"

# What the library binds to a variable, and the literal to put there instead.
# The pipetting numbers are the ones VENUS itself wrote in Hamilton's own
# Demo_Movements, under the same parameter ids.
DEFAULTS = {
    "initializeAlways": "0",
    "userResponseTime": "0",
    "tipPickupChannelUse": "2", "tipEjectChannelUse": "2",
    "aspirateChannelUse": "2", "dispenseChannelUse": "2",
    "tipPickupSequenceCounting": "1", "tipEjectSequenceCounting": "1",
    "aspirateSequenceCounting": "1", "dispenseSequenceCounting": "1",
    "tipEjectUseDefaultWaste": "0",
    "aspirateCLLDSensitivity": "0", "dispenseCLLDSensitivity": "0",
    "aspiratePLLDSensitivity": "0",
    "aspirateLiquidFollowing": "0", "dispenseLiquidFollowing": "0",
    "aspirateMaxHeightDiff": "0",
    "aspirateMixPosition": "0", "dispenseMixPosition": "0",
    "aspirateMixCycles": "0", "dispenseMixCycles": "0",
    "aspirateMixVolume": "0", "dispenseMixVolume": "0",
    "aspirateSubmergeDepth": "2", "dispenseSubmergeDepth": "2",
    "aspirateFluidHeight": "0", "dispenseFluidHeight": "0",
    "aspirateMode": "0", "dispenseMode": "1",      # aspirate all, dispense jet empty
    # A channel pattern left as a variable name is read a letter at a time, and
    # the run stops on "Actual value was t". Every step gets one, even where the
    # channel use ignores it.
    "tipPickupChannelVariable": "11111111", "tipEjectChannelVariable": "11111111",
    "aspirateChannelVariable": "11111111", "dispenseChannelVariable": "11111111",
}

# A parameter bound to a variable is written with the text tag "1". Give it a
# literal and VENUS wants the tag that matches the value, or the run stops with
# "Integer value expected: '0' found in key AlwaysInitialize". These ids take a
# float; everything else that this module makes literal takes an integer.
FLOAT_KEYS = {"-534183622", "-534183700", "-534183908", "-534183913", "-534183915",
              "-534183924", "-534183925", "-534183926", "-534183928", "-534183629"}
TEXT_KEYS = {"SequenceObject", "SequenceName", "ChannelPattern", "LiquidName"}

# the general steps, which carry their code in the .hsl and have no .stp entry
GENERAL = {
    "SetVariable": "{B31F3543-5D80-11d4-A5EB-0050DA737D89}",
    "Loop":        "{B31F3532-5D80-11d4-A5EB-0050DA737D89}",
    "SetPosition": "{B31F353A-5D80-11d4-A5EB-0050DA737D89}",
    "SetCount":    "{B31F353C-5D80-11d4-A5EB-0050DA737D89}",
    "If":          "{B31F3531-5D80-11d4-A5EB-0050DA737D89}",
    "Break":       "{B31F3533-5D80-11d4-A5EB-0050DA737D89}",
    "FileOpen":    "{B31F3534-5D80-11d4-A5EB-0050DA737D89}",
    "FileRead":    "{B31F3536-5D80-11d4-A5EB-0050DA737D89}",
    "FileWrite":   "{B31F3537-5D80-11d4-A5EB-0050DA737D89}",
    "FileClose":   "{B31F3538-5D80-11d4-A5EB-0050DA737D89}",
    "Abort":       "{930D6C31-8EFB-11d4-A3BA-002035848439}",
    "UserOutput":  "{21E07B31-8D2E-11d4-A3B8-002035848439}",
    "SubmethodCall": "{7C4EF7A7-39BE-406a-897F-71F3A35B4093}",
}

# a worklist column's type, as the File: Open step writes it
# File: Open modes, as the step writes them
FILE_MODE = {"read": ("12036", "hslRead", "Open file to read"),
             "write": ("12037", "hslWrite", "Open file to write"),
             "append": ("12038", "hslAppend", "Open file to append")}

FIELD_TYPE = {"string": ("12041", "hslString"),
              "float":  ("12040", "hslFloat"),
              "integer": ("12042", "hslInteger")}

DIALOG_CLSID = "{998A7CCC-4374-484D-A6ED-E8A4F0EB71BA}"

CHANNELS = "10000000"


# the volume of a channel row: the aspirate and the dispense name it differently
VOLUME_KEY = {"Aspirate": "-534183924", "Dispense": "-534183908"}
CHANNEL_GROUP = "-534183936"


def _per_channel(toks: list[str], key: str, values: list[str]) -> list[str]:
    """Give each channel its own value for one parameter.

    The channel rows of an aspirate or dispense live in the group
    ``(-534183936``, one sub-group per row named for its index: ``(0`` is
    channel 1. A row the caller says nothing about is left as it is.
    """
    out = list(toks)
    rows = hxtext.subgroups(out, CHANNEL_GROUP)
    for n, value in enumerate(values):
        start, end = rows[str(n + 1)]
        for i in range(start, end):
            if out[i][1:] == key and out[i][:1] in "1345":
                out[i] = _retag(out[i], value)
                out[i + 1] = value
    return out


def _retag(key: str, value: str) -> str:
    """The key with the tag its literal needs: 1 text, 3 integer, 5 float."""
    name = key[1:]
    if name in TEXT_KEYS:
        return "1" + name
    if not re.fullmatch(r"-?\d+(\.\d+)?", value):
        # a variable or an expression: the tag stays text, or VENUS reads the
        # name as the number zero and pipettes 0.0 uL without complaining
        return "1" + name
    return ("5" if name in FLOAT_KEYS or "." in value else "3") + name


def literals(toks: list[str], bound: dict[str, str]) -> list[str]:
    """Put literals where the library bound variables, and fix the keys' tags."""
    out = list(toks)
    for i, t in enumerate(out):
        if t in bound and i and out[i - 1][:1] in "1345":
            out[i] = bound[t]
            out[i - 1] = _retag(out[i - 1], out[i])
    return out


def guid() -> str:
    g = uuid.uuid4().hex
    return f"{g[:8]}_{g[8:12]}_{g[12:16]}_{g[16:32]}"


def _demo() -> dict[str, list[str]]:
    """Every step block VENUS wrote in Demo_Movements, by guid."""
    return {e[1]: e[3] for e in hxtext.unpack(DEMO.read_bytes())}


def _library() -> dict[str, bytes]:
    return hxtext.read(SMART)


@dataclass
class NativeMethod:
    """A method written as the three files the Method Editor wants."""

    name: str
    layout: Path
    steps: list[tuple[str, str, str]] = field(default_factory=list)   # tag, guid, code
    blocks: list[bytes] = field(default_factory=list)                 # .stp blocks
    general: list[bytes] = field(default_factory=list)                # .med blocks
    decls: list[str] = field(default_factory=list)
    libs: list[str] = field(default_factory=list)
    _dir: Path | None = None
    on_abort: list[str] = field(default_factory=list)
    subs: list[tuple[str, str, list[str], list[str]]] = field(default_factory=list)
    _lib: dict[str, bytes] = field(default_factory=_library)
    _demo: dict[str, list[str]] = field(default_factory=_demo)
    _n: int = 0

    # ------------------------------------------------------------- the steps
    def step(self, kind: str, values: dict[str, str] | None = None,
             sequences: dict[str, str] | None = None, volume: str | None = None,
             sequences_by_var: dict[str, str] | None = None,
             volumes: list[str] | None = None) -> str:
        """Add an instrument step, and its parameters, to all three files."""
        clsid, template = STEP[kind]
        g = guid()
        toks = hxtext.tokens(self._lib[template])
        toks = hxtext.set_first(toks, "1CommandStepFileGuid", g)
        bound = dict(DEFAULTS)
        # every channel row is checked, even the ones the pattern leaves out,
        # so the rows the caller says nothing about still need a number
        if volume is None and volumes:
            volume = volumes[0]
        if volume is not None:
            bound["aspirateVolumes[*]"] = volume
            bound["dispenseVolumes[*]"] = volume
        toks = literals(toks, bound)
        for var, seq in (sequences_by_var or {}).items():
            # the library names a per-step key after its sequence variable;
            # VENUS writes it after the sequence itself, as "3ML_STAR.Tips1000_1"
            toks = hxtext.replace_token(toks, "3" + var, "3" + seq)
            toks = hxtext.replace_token(toks, var, seq)
        for key, value in (values or {}).items():
            toks = hxtext.set_all(toks, key, value)
        bindings: dict[str, list[list[str]]] = {}
        if volume is not None and not re.fullmatch(r"-?\d+(\.\d+)?", volume):
            # the volume is a variable: tie it to every channel row of the step
            bindings[volume] = [[str(n), "30", CHANNEL_GROUP, "31", str(n + 1),
                                 "32", VOLUME_KEY[kind]] for n in range(16)]
        if volumes:
            toks = _per_channel(toks, VOLUME_KEY[kind], volumes)
        toks = hxtext.set_all(toks, "1StepName", kind)
        toks = hxtext.set_group(toks, "Variables",
                                hxtext.variables_group(sequences or {}, bindings))
        self.blocks.append(hxtext.emit("HxPars", 3, g, toks))
        # the editor wants an entry of its own for every step, even one whose
        # parameters are in the .stp; this is the shape VENUS writes
        self.general.append(hxtext.emit("HxPars", 3, g, ["33", "1", "(1", "10", "", ")", ")"]))
        self._n += 1
        self.steps.append((f"ML_STAR:{{{clsid}}}", g, self._code(kind, clsid, g)))
        return g

    def step_demo(self, kind: str, labware: dict[str, str] | None = None,
                  volume: str | None = None,
                  values: dict[str, str] | None = None) -> str:
        """A CO-RE 384 head or iSWAP step, cloned from the one VENUS wrote.

        `labware` maps the labware Demo_Movements used to the one this method
        wants, by value: the iSWAP names its source and its target with the
        same keys, so only the value tells them apart. The Variables group
        names a sequence as `3ML_STAR.<id>`, so both forms are swapped.
        """
        clsid, template = STEP_DEMO[kind]
        g = guid()
        toks = list(self._demo[template])
        toks = hxtext.set_first(toks, "1CommandStepFileGuid", g)
        for old, new in (labware or {}).items():
            toks = hxtext.replace_token(toks, old, new)
            toks = hxtext.replace_token(toks, "3" + old, "3" + new)
            # in the Variables group the labware is the group's own name,
            # written "(ML_STAR.X"; VENUS reads the target from there, so a
            # block whose TargetData alone is swapped still goes to the old site
            toks = hxtext.replace_token(toks, "(" + old, "(" + new)
        if volume is not None:
            key = VOLUME_KEY_384[kind]
            if re.fullmatch(r"-?\d+(\.\d+)?", volume):
                toks = hxtext.set_all(toks, key, volume)
            else:
                # A value tied to a variable keeps the text tag and is named in
                # the Variables group; the path walks the volume group and then
                # the key inside it. Without the entry the run pipettes 0 uL.
                toks = hxtext.replace_token(toks, key, "1" + key[1:])
                toks = hxtext.set_all(toks, "1" + key[1:], volume)
                i = toks.index("(Variables")
                toks = (toks[:i + 1]
                        + ["(-534118398", f"({volume}",
                           "(0", "30", VOLUME_GROUP_384, "31", key[1:], ")", ")", ")"]
                        + toks[i + 1:])
        for key, value in (values or {}).items():
            toks = hxtext.set_all(toks, key, value)
        toks = hxtext.set_all(toks, "1StepName", kind)
        self.blocks.append(hxtext.emit("HxPars", 3, g, toks))
        self.general.append(hxtext.emit("HxPars", 3, g, ["33", "1", "(1", "10", "", ")", ")"]))
        self._n += 1
        self.steps.append((f"ML_STAR:{{{clsid}}}", g, self._code(kind, clsid, g)))
        return g

    @staticmethod
    def _code(kind: str, clsid: str, g: str) -> str:
        call = f'ML_STAR._{clsid.replace("-", "_")}("{g}"); // {kind}'
        if kind.startswith("Head384") or kind in (
                "Initialize", "TipPickUp", "Aspirate", "Dispense", "TipEject"):
            return "{\r\n\tvariable arrRetValues[];\r\n\tarrRetValues = " + call + "\r\n}"
        return "{\r\n\t" + call + "\r\n}"

    # ----------------------------------------------------------- general steps
    # These carry their code in the .hsl itself and have no .stp entry; their
    # parameters, and the line the editor draws for them, live in the .med.

    def _general(self, kind: str, code: str, pars: list[str], g: str | None = None) -> str:
        g = g or guid()
        self._n += 1
        self.steps.append((GENERAL[kind], g, code))
        if pars:
            self.general.append(hxtext.emit("HxPars", 3, g, pars))
        return g

    def submethod(self, name: str, signature: str, body: list[str],
                  locals_: list[str] | None = None) -> None:
        """A function of the method's own, written into the `.sub`.

        `signature` is the parameter list as HSL wants it; a result comes
        back through a `variable&`. Anything in `locals_` is declared inside
        the function, so it never reaches the method's variable list.
        """
        self.subs.append((name, signature, list(locals_ or []), list(body)))

    @staticmethod
    def _params(signature: str) -> list[tuple[str, int]]:
        """The parameter names of an HSL signature, with the editor's direction.

        The Method Editor writes 1 for an input, 2 for in and out, 3 for an
        output. A `variable&` can be written to, so it is in and out.
        """
        out = []
        for part in signature.split(","):
            part = part.strip()
            if not part:
                continue
            out.append((part.split()[-1].lstrip("&"), 2 if "&" in part else 1))
        return out

    def call(self, code: str, label: str | None = None) -> str:
        """A Submethod Call step: one line in the method for a whole block.

        The editor wants more than the code: the function's name, one entry
        per parameter, and the arguments as a ParamValue group bound to the
        method's variables. Read out of a step the editor wrote itself,
        2026-12-31; a step without them cannot be opened.
        """
        text = label or code
        name = code.split("(")[0].strip()
        args = [a.strip() for a in
                code[code.find("(") + 1: code.rfind(")")].split(",") if a.strip()]
        params = next((self._params(sig) for n, sig, _l, _b in self.subs if n == name),
                      [(f"p{n + 1}", 2) for n in range(len(args))])
        sub = f"{self.name}.sub"
        fields: list[str] = ["(FunctionPars", "3-534642658", "16", "(-533921770"]
        for n, (pname, direction) in enumerate(params):
            fields += [f"({n}", "3-534642680", str(n), "3-534642681", "23",
                       "3-534642682", "23", "1-534642683", pname,
                       "1-534642685", sub, "3-534642642", "0",
                       "1-533921767", "", "3-533921768", str(direction),
                       "3-534642677", "1", "1-533921769", "", ")"]
        fields += [")", "1-533921771", "", "1-534642685", sub, "3-534642677", "0", ")"]
        values: list[str] = ["(ParamValue"]
        bound: list[str] = ["(Variables", "(-533921792", f"({name}", "(0", "10",
                            "FunctionName", ")", ")", ")", "(-534118398"]
        for n, arg in enumerate(args):
            values += [f"1Value.{n}", arg]
            bound += [f"({arg}", "(0", "10", "ParamValue", "11", f"Value.{n}", ")", ")"]
        values.append(")")
        bound += [")", ")"]
        return self._general("SubmethodCall", code,
                             ["1ReturnValue", "", "1FunctionName", name,
                              "3FieldCount", str(len(params))]
                             + fields
                             + ["3ParsCommandVersion", "1", "(BlockData", "(1",
                                "1-533921780", text, "1-533921781", "Submethod Call",
                                "1-533921782", "MECCStepSubmethodCall.bmp",
                                "1-533921779", code, ")", ")",
                                "1Timestamp", "2026-12-28 00:00:00"]
                             + values + bound + [")"])
    def declare(self, name: str) -> None:
        """Declare a variable without writing a step that sets it.

        A variable the WebAPI sets as an input must not be assigned by the
        method, or the assignment overwrites what was passed in. The editor
        shows it in the variable list all the same.
        """
        if f"variable {name};" not in self.decls:
            self.decls.append(f"variable {name};")

    def variable(self, name: str, expr: str = "0") -> str:
        """Declare a variable and set it, as the Set Variable step does."""
        if f"variable {name};" not in self.decls:
            self.decls.append(f"variable {name};")
        return self._general("SetVariable", f"{name} = {expr};",
                             ["3TrExpression", "0", "1Expression", "0", "1Result", name,
                              "3ParsCommandVersion", "1", "(BlockData", "(1",
                              "1-533921780", f"'{name}' = '{expr}'",
                              "1-533921781", "Assignment", "1-533921782", "Assignment.bmp",
                              "1-533921779", f"{name} = {expr};", ")", ")",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118398", f"({name}", "(0", "10", "Result",
                              ")", ")", ")", ")", ")"])

    def set_position(self, sequence: str, position: str = "1") -> str:
        """Put a sequence back to a position, the way Sequence: Set Current Position does."""
        full = f"ML_STAR.{sequence}"
        return self._general("SetPosition", f"{full}.SetCurrentPosition({position});",
                             ["1SequenceObject", full, "3SequencePosition", position,
                              "3ParsCommandVersion", "1", "(BlockData", "(1",
                              "1-533921780", f"current position of sequence '{full}' = '{position}'",
                              "1-533921781", "Sequence: Set Current Position",
                              "1-533921782", "Set_Sequence.bmp",
                              "1-533921779", f"{full}.SetCurrentPosition({position});", ")", ")",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118399", f"({full}", "(0", "10",
                              "SequenceObject", ")", ")", ")", ")", ")"])

    def set_count(self, sequence: str, count: str) -> str:
        """Cut a sequence to as many positions as there are samples.

        With "all sequence positions" as the channel use, this is what makes a
        part-full last column work without any channel-pattern arithmetic:
        VENUS uses as many channels as the sequence has positions left.
        """
        full = f"ML_STAR.{sequence}"
        return self._general("SetCount", f"{full}.SetCount({count});",
                             ["1SequenceObject", full, "3NbrOfSequenceElements", count,
                              "3ParsCommandVersion", "1", "(BlockData", "(1",
                              "1-533921780", f"end position of sequence '{full}' = '{count}'",
                              "1-533921781", "Sequence: Set End Position",
                              "1-533921782", "Set_total_sequence.bmp",
                              "1-533921779", f"{full}.SetCount({count});", ")", ")",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118399", f"({full}", "(0", "10",
                              "SequenceObject", ")", ")", ")", ")", ")"])

    def custom_dialog(self, title: str, fields: list[tuple[str, str, str, str]],
                      timeout: str = "0") -> str:
        """A Custom Dialog step: the menu a scientist fills in before the run.

        Each field is (variable, label, default, decimals). The dialog's own
        XAML lives in the step, and each box is tied to a method variable by an
        HxVariableBinding in the window's resources, which is how a value typed
        in the dialog reaches the method. `timeout` in seconds closes the
        dialog on its own, which is what lets a run go through unattended.
        """
        handle = "customDialog" + uuid.uuid4().hex
        self.decls.append(f"dialog {handle};")
        bindings, controls, top = [], [], 20
        for var, label, default, decimals in fields:
            if f"variable {var};" not in self.decls:
                self.decls.append(f"variable {var};")
            name = "num" + var
            bindings.append(
                f'<hhcdf:HxVariableBinding BindingMode="InOut" PropertyName="Value" '
                f'ElementName="{name}" VariableName="{var}" x:Key="{name}Value" />')
            controls.append(
                f'<hhcdf:HxTextBlockCtrl Text="{label}" Name="lbl{var}" Width="200" '
                f'Height="22" Canvas.Left="20" Canvas.Top="{top}" />'
                f'<hhcdf:HxNumericUpDownCtrl Name="{name}" Value="{default}" Minimum="0" '
                f'Maximum="10000" DecimalPlaces="{decimals}" Width="100" Height="24" '
                f'Canvas.Left="230" Canvas.Top="{top}" />')
            top += 40
        xaml = (
            f'<Window Title="{title}" ResizeMode="NoResize" Background="#FFF5F5F5" '
            f'Width="400" Height="{top + 90}" '
            'xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" '
            'xmlns:hhcdf="clr-namespace:Hamilton.HxCustomDialog.Framework;'
            'assembly=Hamilton.HxCustomDialogCore" '
            'xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml">'
            '<Window.Resources>'
            '<hhcdf:HxTheme Value="Default" x:Key="HxThemeResourceKey" />'
            + "".join(bindings) +
            '</Window.Resources><hhcdf:HxCanvasCtrl Focusable="True">'
            + "".join(controls) +
            f'<hhcdf:HxButtonCtrl ClosesDialog="True" ReturnValue="1" IsDefault="True" '
            f'TabIndex="9999" Name="buttonOk" Width="78" Height="22" Canvas.Left="290" '
            f'Canvas.Top="{top + 10}">OK</hhcdf:HxButtonCtrl>'
            '</hhcdf:HxCanvasCtrl></Window>')
        # The binding is code, not XAML. "In/Out" in the dialog editor means
        # the method puts the variable into the box before the dialog shows and
        # takes it back out after the operator closes it.
        lines = [f'{handle}.InitCustomDialog( "%guid%" );']
        lines += [f'{handle}.SetCustomDialogProperty( "num{var}.Value", {var} );'
                  for var, _, _, _ in fields]
        lines.append(f'{handle}.ShowCustomDialog();')
        lines += [f'{var} = {handle}.GetCustomDialogProperty( "num{var}.Value" );'
                  for var, _, _, _ in fields]
        code = "\r\n".join(lines)
        g = guid()
        on = "1" if timeout != "0" else "0"
        pars = ["1DialogHandle", handle,
                "6AutocloseTimeoutEnabled", on, "4Timeout", "0",
                "1DialogTitle", title, "3AutocloseResult", "1",
                "1DefaultControl", "", "1Xaml", xaml,
                "1TemplateName", "Blank", "4AutocloseTimeout", timeout,
                "(Pictures", ")", "3ParsCommandVersion", "1",
                "(BlockData", "(1", "1-533921782", "CDStepCustomDialog.bmp",
                "1-533921779", code.replace(handle, "%dialogHandle%")
                .replace("%guid%", "%instanceId%"), ")", ")",
                "6TimeoutEnabled", "0", "1Timestamp", "2026-12-28 00:00:00",
                "(Variables", "(-534118385", f"({handle}", "(0", "10", "DialogHandle",
                ")", ")", ")", ")", "3StartLocation", "0", ")"]
        self._n += 1
        self.steps.append((DIALOG_CLSID, g, code.replace("%guid%", g)))
        self.general.append(hxtext.emit("HxPars", 3, g, pars))
        return g

    # ------------------------------------------------------------- worklists
    # A worklist keeps the method fixed and lets a file carry the work. The
    # File: Open step maps the file's named columns straight onto method
    # variables, so every File: Read fills them with the next row.

    def file_open(self, handle: str, path: str,
                  columns: list[tuple[str, str, str]], delimiter: str = ",",
                  header: bool = True, mode: str = "read") -> str:
        """Open a delimited text file for reading, one variable per column.

        `columns` is (column name in the file, method variable, type). With
        `header` false the file has no header line and the columns are taken
        in order, which is what lets a method check the header itself and say
        plainly what is wrong with it.
        """
        if not header:
            columns = [(str(n), var, kind)
                       for n, (_, var, kind) in enumerate(columns, start=1)]
        if f"file {handle};" not in self.decls:
            self.decls.append(f"file {handle};")
        for _, var, _ in columns:
            if f"variable {var};" not in self.decls:
                self.decls.append(f"variable {var};")
        # the column's name is an expression, not a literal, so it needs a
        # variable of its own holding the name the file's header row uses
        for name, _, _ in columns:
            self.variable("col" + name, f'"{name}"')
        lines = [f'{handle}.AddField(col{name}, {var}, {FIELD_TYPE[kind][1]}'
                 + (", 255);" if kind == "string" else ");")
                 for name, var, kind in columns]
        lines.append(f'{handle}.SetDelimiter("{delimiter}");')
        lines.append(f"if( 0 == {handle}.Open({path}, {FILE_MODE[mode][1]}) )")
        lines.append("{")
        lines.append("    MECC::RaiseRuntimeErrorEx(-1523711743, MECC::IDS::stepNameFileOpen,"
                     f' MECC::IDS::errorStepFileOpenFailed, {path}, "HxMetEdCompCmd");')
        lines.append("}")
        code = "\r\n".join(lines)
        fields: list[str] = ["(Field"]
        for n, (name, var, kind) in enumerate(columns, start=1):
            fields += [f"({n}", "3FieldType", FIELD_TYPE[kind][0],
                       "1FieldVariable", var, "1FieldName", "col" + name]
            if kind == "string":
                fields += ["3FieldWidth", "255"]
            fields.append(")")
        fields.append(")")
        bound: list[str] = []
        for n, (name, var, kind) in enumerate(columns, start=1):
            bound += [f"({var}", "(0", "10", "Field", "31", str(n), "12", "FieldVariable", ")", ")",
                      f"(col{name}", "(0", "10", "Field", "31", str(n), "12", "FieldName", ")", ")"]
        bound += [f"({path}", "(0", "10", "FileName", ")", ")"]
        desc = (f"File handle '{handle}' (File name: '{path}'),  Mode: '{FILE_MODE[mode][2]}'.\n"
                + "Columns:\n"
                + "".join(f"{var} = {name} ({kind.capitalize()})\n" for name, var, kind in columns)
                + f"Delimiter: '{delimiter}' (User defined).")
        pars = (["3ExtendedPropertyIMEX", "0", "1CommandString", "", "3Mode", FILE_MODE[mode][0],
                 "3ExtendedPropertyHDR", "0" if header else "1",
                 "1ConnectionString", "", "3Delimiter", "12045"]
                + fields
                + ["1UserDefinedDelimiter", f'"{delimiter}"', "3FileType", "2",
                   "3FieldCount", str(len(columns)), "1FileName", path, "1Table", "",
                   "1File", handle, "3ParsCommandVersion", "1",
                   "(BlockData", "(1", "1-533921780", desc,
                   "1-533921781", "File: Open", "1-533921782", "File_open.bmp",
                   "1-533921779", code, ")", ")",
                   "1Timestamp", "2026-12-28 00:00:00",
                   "(Variables", "(-534118398"] + bound
                + [")", "(-534118389", f"({handle}", "(0", "10", "File", ")", ")", ")", ")", ")"])
        return self._general("FileOpen", code, pars)

    def file_read(self, handle: str) -> str:
        """Pull the next row of the file into the variables File: Open named."""
        code = (f"if( 0 == {handle}.ReadRecord() )\r\n{{\r\n"
                "    MECC::RaiseRuntimeErrorEx(-1490157312, MECC::IDS::stepNameFileRead,"
                ' MECC::IDS::errorStepFailed, "", "HxMetEdCompCmd");\r\n}')
        return self._general("FileRead", code,
                             ["1File", handle, "3ParsCommandVersion", "1",
                              "(BlockData", "(1", "1-533921780", f"Read from file '{handle}'",
                              "1-533921781", "File: Read", "1-533921782", "File_read.bmp",
                              "1-533921779", code, ")", ")",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118389", f"({handle}", "(0", "10", "File",
                              ")", ")", ")", ")", ")"])

    def file_write(self, handle: str) -> str:
        """Write the variables File: Open named as the file's next row."""
        code = (f"if( 0 == {handle}.WriteRecord() )\r\n{{\r\n"
                "    MECC::RaiseRuntimeErrorEx(-1490157312, MECC::IDS::stepNameFileWrite,"
                ' MECC::IDS::errorStepFailed, "", "HxMetEdCompCmd");\r\n}')
        return self._general("FileWrite", code,
                             ["1File", handle, "3ParsCommandVersion", "1",
                              "(BlockData", "(1", "1-533921780", f"Write to file '{handle}'",
                              "1-533921781", "File: Write", "1-533921782", "File_write.bmp",
                              "1-533921779", code, ")", ")",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118389", f"({handle}", "(0", "10", "File",
                              ")", ")", ")", ")", ")"])

    def file_close(self, handle: str) -> str:
        code = (f"if( 0 != {handle}.Close() )\r\n{{\r\n"
                "    MECC::RaiseRuntimeErrorEx(-1456602880, MECC::IDS::stepNameFileClose,"
                ' MECC::IDS::errorStepFailed, "", "HxMetEdCompCmd");\r\n}\r\n'
                f"{handle}.RemoveFields();")
        return self._general("FileClose", code,
                             ["1File", handle, "3ParsCommandVersion", "1",
                              "(BlockData", "(1", "1-533921780", f"Close file '{handle}'",
                              "1-533921781", "File: Close", "1-533921782", "File_close.bmp",
                              "1-533921779", code, ")", ")",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118389", f"({handle}", "(0", "10", "File",
                              ")", ")", ")", ")", ")"])

    # --------------------------------------------------- telling the operator
    def user_output(self, text: str, title: str = "Error", handle: str | None = None,
                    timeout: str = "0") -> str:
        """A message box the operator has to acknowledge.

        `timeout` is in seconds; "0" waits for the operator for ever. A run
        with nobody in front of it should give a number, so that the method
        ends by itself instead of holding the instrument.
        """
        handle = handle or ("dlg" + guid().replace("_", "")[:16])
        if f"dialog {handle};" not in self.decls:
            self.decls.append(f"dialog {handle};")
        code = (f"{handle}.SetOutput({text});\r\n"
                f'{handle}.ShowOutput(Translate("{title}"),'
                " hslOKOnly | hslInformation | hslDefButton1, "
                + ("hslInfinite" if timeout == "0" else timeout) + ");")
        return self._general("UserOutput", code,
                             ["1Timeout", "" if timeout == "0" else timeout,
                              "1ReturnValue", "", "1Title", f'"{title}"',
                              "3ButtonType", "11122", "1Dialog", handle,
                              "(Field", "(1", "1FieldOutput", text, "3NewLine", "0", ")", ")",
                              "3TimeoutInfinite", "1" if timeout == "0" else "0",
                              "3FieldCount", "1",
                              "3IconType", "11131", "1Sound", "",
                              "3ParsCommandVersion", "1", "(BlockData", "(1",
                              "1-533921780", f"Output: {text}",
                              "1-533921781", "User Output", "1-533921782", "User_Output.bmp",
                              "1-533921779", code, ")", ")",
                              "3ButtonDefault", "11140",
                              "1Timestamp", "2026-12-28 00:00:00",
                              "(Variables", "(-534118385", f"({handle}", "(0", "10", "Dialog",
                              ")", ")", ")", "(-534118398", f"({text}", "(0", "10", "Field",
                              "31", "1", "12", "FieldOutput", ")", ")", ")", ")", ")"])

    def abort(self) -> str:
        """Stop the method here."""
        return self._general("Abort", "abort;",
                             ["(BlockData", "(1", "1-533921780", "",
                              "1-533921781", "Abort (text from config)",
                              "1-533921782", "Abort.bmp", "1-533921779", "abort;", ")", ")", ")"])

    @contextmanager
    def if_then(self, test: str):
        """An If, with its own End If, as the editor draws it."""
        g = guid()
        self._general("If", f"if ({test})\r\n{{",
                      ["1Condition", test, "3ParsCommandVersion", "1",
                       "(BlockData", "(1",
                       "1-533921780", f"if '{test}'", "1-533921781", "If, Then",
                       "1-533921782", "If_Then.bmp", "1-533921779", f"if ({test})\n{{", ")",
                       "(2", "1-533921780", f"if '{test}'", "1-533921781", "End If",
                       "1-533921782", "End_If_Then.bmp", "1-533921779", "}", ")", ")",
                       "1Timestamp", "2026-12-28 00:00:00", ")"], g)
        try:
            yield
        finally:
            self._n += 1
            self.steps.append((GENERAL["If"], g, "}"))

    @contextmanager
    def loop(self, counter: str, times: str):
        """A loop, written once. Both ends of it share one guid and one .med entry."""
        if f"variable {counter};" not in self.decls:
            self.decls.append(f"variable {counter};")
        g = guid()
        head = (f"{{\r\nfor({counter} = 0; {counter} < {times};)\r\n{{\r\n"
                f"{counter} = {counter} + 1;")
        self._general("Loop", head,
                      ["3ComparisonOperator", "11102", "1LeftComparisonValue", "",
                       "1LoopCounter", counter, "3NbrOfIterations", str(times),
                       "3ParsCommandVersion", "1", "(BlockData", "(1",
                       "1-533921780", f"'{times}' times\n'{counter}'",
                       "1-533921781", "Loop", "1-533921782", "Loop.bmp",
                       "1-533921779", head, ")", "(2",
                       "1-533921780", f"'{times}' times\n'{counter}'",
                       "1-533921781", "End Loop", "1-533921782", "End_Loop.bmp",
                       "1-533921779", "}\n}", ")", ")",
                       "1Timestamp", "2026-12-28 00:00:00", "3LoopMode", "0",
                       "(Variables", "(-534118398", f"({counter}", "(0", "10", "LoopCounter",
                       ")", ")", ")", ")", "1RightComparisonValue", "", ")"], g)
        try:
            yield
        finally:
            self._n += 1
            self.steps.append((GENERAL["Loop"], g, "}\r\n}"))

    # ------------------------------------------------------------ the files
    def hsl(self) -> str:
        # The Method Editor refuses a token longer than 80 characters, and a
        # full path to the layout is one token. Hamilton's own methods name
        # the layout relative to the method's folder, so do the same.
        lay = str(self.layout)
        if self._dir is not None:
            rel = os.path.relpath(self.layout, self._dir)
            if len(rel) < len(lay):
                lay = rel
        lay = lay.replace("\\", "\\\\")
        # An editor-native method starts with its own .res include: the editor
        # reads the first lines as a header, and anything before it makes the
        # open fail "while looking for HxCfgFile keyword". Libraries belong in
        # the template include block further down, the way Hamilton writes them.
        out = [f'#include "{self.name}.res"',
               f'global device ML_STAR ("{lay}", "ML_STAR", hslTrue);',
               '/* {{ 2 "LibraryInsertLine" "" */ // }} ""']
        out += self.decls
        out += ['/* {{ 2 "VariableInsertLine" "" */ // }} ""',
                '// {{ 2 "TemplateIncludeBlock" ""',
                ' namespace _Method { #include "HSLMETEDLib.hs_" } ',
                ' namespace _Method { #include "HSLMECCLib.hs_" } ']
        out += [f' namespace _Method {{ #include "{lib}" }} ' for lib in self.libs]
        out += ['// }} ""',
                '// {{{ 2 "LocalSubmethodInclude" ""',
                ' namespace _Method {  #include __filename__ ".sub"  } ',
                '// }} ""',
                '/* {{ 2 "ProcessInsertLine" "" */ // }} ""',
                '// {{{ 5 "main" "Begin"',
                'namespace _Method { method main(  ) void {',
                '// }} ""',
                '// {{ 5 "main" "InitLocals"',
                '// }} ""',
                '// {{ 2 "AutoInitBlock" ""',
                '::RegisterAbortHandler( "OnAbort");',
                '// }} ""']
        for n, (tag, g, code) in enumerate(self.steps, start=1):
            out.append(f'// {{{{ {n} 1 0 "{g}" "{tag}"')
            out.append(code)
            out.append('// }} ""')
        out += ['// {{ 2 "AutoExitBlock" ""', '// }} ""',
                '// {{{ 5 "main" "End"', '} }', '// }} ""']
        return "\r\n".join(out) + "\r\n"

    def med(self) -> bytes:
        """The diagram, carried across from a method VENUS wrote, plus the rest."""
        src = hxtext.read(SCAFFOLD)
        keep = ["ActivityData", "HxMetEdData", "HxMetEd_MainDefinition",
                "HxMetEd_Outlining"]
        return hxtext.build([src[k] for k in keep] + [self._submethods(src)]
                            + self.general)

    def _submethods(self, src) -> bytes:
        """Register every submethod, the way the editor does.

        Writing the function into the `.sub` is not enough: a submethod the
        `.med` does not list is invisible in the editor, and a call to it
        cannot be opened. Each entry carries the parameter names and their
        directions. Read out of a method the editor wrote, 2026-12-31.
        """
        block = src["HxMetEd_Submethods"]
        entries: list[str] = ["(-533725162"]
        for n, (sub, signature, _locals, _body) in enumerate(self.subs):
            entries.append(f"({n}")
            entries.append("(-533725169")
            for i, (pname, direction) in enumerate(self._params(signature)):
                entries += [f"({i}", "1-533725163", "", "1-533725164", "",
                            "3-533725165", "1", "3-533725166", str(direction),
                            "1-533725167", "", "1-533725168", pname, ")"]
            entries += [")", "1-533725170", "", "3-533725171", "0",
                        "1-533725161", sub, "3-533725172", "0", ")"]
        entries += [f"({len(self.subs)}", "(-533725169", ")", "1-533725170", "",
                    "3-533725171", "0", "1-533725161", "OnAbort",
                    "3-533725172", "1", ")", ")"]
        tail = ["3-533725173", "4", "6-533725154", "0", "6-533725155", "0",
                "6-533725156", "0", "1-533725158", "", "1-533725160", "", ")"]
        return hxtext.emit("HxPars", 3, "HxMetEd_Submethods", entries + tail)

    def stp(self) -> bytes:
        return hxtext.build(self.blocks)

    # ------------------------------------------------------------- on disk
    def write(self, out_dir: Path) -> Path:
        """All five files, each signed the way VENUS signs its own."""
        sys.path.insert(0, str(HAM / "PyBridge"))
        from venus_bridge.hsl_sign import sign_bytes

        out_dir.mkdir(parents=True, exist_ok=True)
        self._dir = out_dir
        hsl = out_dir / f"{self.name}.hsl"
        hsl.write_bytes(sign_bytes(self.hsl().encode("cp1252"), "//"))
        (out_dir / f"{self.name}.stp").write_bytes(self.stp())
        (out_dir / f"{self.name}.med").write_bytes(self.med())
        src = HAM / "Methods" / "VenusAgent" / "T01_Native" / "Demo_Movements.sub"
        sub = src.read_bytes().split(b"// $$author=")[0].decode("cp1252")
        if self.on_abort:
            # VENUS calls OnAbort when a run is aborted, and the handler it
            # writes is empty, so an aborted run keeps its tips. Anything that
            # has to come off goes in here.
            mark = '// {{{ 5 "OnAbort" "End"'
            body = "".join(line + "\r\n" for line in self.on_abort)
            sub = sub.replace(mark, body + mark)
        if self.subs:
            fwd = '// {{{ 2 "SubmethodForwardDeclaration" ""'
            tail = '/* {{ 2 "SubmethodInsertLine" "" */'
            decls, bodies = [], []
            for name, signature, locals_, body in self.subs:
                decls.append(f"function {name}( {signature} ) void ;")
                bodies += [f'// {{{{{{ 5 "{name}" "Begin"',
                           f"function {name}( {signature} ) void {{",
                           '// }} ""',
                           f'// {{{{ 5 "{name}" "InitLocals"']
                bodies += [f"variable {v};" for v in locals_]
                bodies += ['// }} ""'] + body + [f'// {{{{{{ 5 "{name}" "End"',
                                                "}", '// }} ""']
            sub = sub.replace(fwd, fwd + "\r\n" + "\r\n".join(decls))
            sub = sub.replace(tail, "\r\n".join(bodies) + "\r\n" + tail)
        (out_dir / f"{self.name}.sub").write_bytes(sign_bytes(sub.encode("cp1252"), "//"))
        (out_dir / f"{self.name}.res").write_bytes(sign_bytes(b"", "//"))
        return hsl
