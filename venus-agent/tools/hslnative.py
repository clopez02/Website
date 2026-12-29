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

import sys
import uuid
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
}

# A parameter bound to a variable is written with the text tag "1". Give it a
# literal and VENUS wants the tag that matches the value, or the run stops with
# "Integer value expected: '0' found in key AlwaysInitialize". These ids take a
# float; everything else that this module makes literal takes an integer.
FLOAT_KEYS = {"-534183622", "-534183700", "-534183908", "-534183913", "-534183915",
              "-534183924", "-534183925", "-534183926", "-534183928", "-534183629"}
TEXT_KEYS = {"SequenceObject", "SequenceName", "ChannelPattern", "LiquidName"}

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
    steps: list[tuple[str, str, str]] = field(default_factory=list)   # kind, guid, code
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
        if volumes:
            toks = _per_channel(toks, VOLUME_KEY[kind], volumes)
        toks = hxtext.set_all(toks, "1StepName", kind)
        toks = hxtext.set_group(toks, "Variables", hxtext.deck_variables(sequences or {}))
        self.blocks.append(hxtext.emit("HxPars", 3, g, toks))
        # the editor wants an entry of its own for every step, even one whose
        # parameters are in the .stp; this is the shape VENUS writes
        self.general.append(hxtext.emit("HxPars", 3, g, ["33", "1", "(1", "10", "", ")", ")"]))
        self._n += 1
        self.steps.append((kind, g, self._code(kind, clsid, g)))
        return g

    @staticmethod
    def _code(kind: str, clsid: str, g: str) -> str:
        call = f'ML_STAR._{clsid.replace("-", "_")}("{g}"); // {kind}'
        if kind in ("Initialize", "TipPickUp", "Aspirate", "Dispense", "TipEject"):
            return "{\r\n\tvariable arrRetValues[];\r\n\tarrRetValues = " + call + "\r\n}"
        return "{\r\n\t" + call + "\r\n}"

    def code(self, hsl: str) -> None:
        """Add a line of plain HSL as its own step, the way a general step is written."""
        g = guid()
        self._n += 1
        self.steps.append(("code", g, hsl))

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
        for n, (kind, g, code) in enumerate(self.steps, start=1):
            clsid = STEP[kind][0] if kind in STEP else None
            tag = f'"ML_STAR:{{{clsid}}}"' if clsid else '"{B31F3543-5D80-11d4-A5EB-0050DA737D89}"'
            out.append(f'// {{{{ {n} 1 0 "{g}" {tag}')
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
