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
}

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
    _lib: dict[str, bytes] = field(default_factory=_library)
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

    @staticmethod
    def _code(kind: str, clsid: str, g: str) -> str:
        call = f'ML_STAR._{clsid.replace("-", "_")}("{g}"); // {kind}'
        if kind in ("Initialize", "TipPickUp", "Aspirate", "Dispense", "TipEject"):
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
        lay = str(self.layout).replace("\\", "\\\\")
        out = [f'#include "{self.name}.res"',
               f'global device ML_STAR ("{lay}", "ML_STAR", hslTrue);',
               '/* {{ 2 "LibraryInsertLine" "" */ // }} ""']
        out += self.decls
        out += ['/* {{ 2 "VariableInsertLine" "" */ // }} ""',
                '// {{ 2 "TemplateIncludeBlock" ""',
                ' namespace _Method { #include "HSLMETEDLib.hs_" } ',
                ' namespace _Method { #include "HSLMECCLib.hs_" } ',
                '// }} ""',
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
                "HxMetEd_Outlining", "HxMetEd_Submethods"]
        return hxtext.build([src[k] for k in keep] + self.general)

    def stp(self) -> bytes:
        return hxtext.build(self.blocks)

    # ------------------------------------------------------------- on disk
    def write(self, out_dir: Path) -> Path:
        """All five files, each signed the way VENUS signs its own."""
        sys.path.insert(0, str(HAM / "PyBridge"))
        from venus_bridge.hsl_sign import sign_bytes

        out_dir.mkdir(parents=True, exist_ok=True)
        hsl = out_dir / f"{self.name}.hsl"
        hsl.write_bytes(sign_bytes(self.hsl().encode("cp1252"), "//"))
        (out_dir / f"{self.name}.stp").write_bytes(self.stp())
        (out_dir / f"{self.name}.med").write_bytes(self.med())
        src = HAM / "Methods" / "VenusAgent" / "T01_Native" / "Demo_Movements.sub"
        (out_dir / f"{self.name}.sub").write_bytes(
            sign_bytes(src.read_bytes().split(b"// $$author=")[0], "//"))
        (out_dir / f"{self.name}.res").write_bytes(sign_bytes(b"", "//"))
        return hsl
