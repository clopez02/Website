"""Build the VVP96 VI strings that MM4 uses for worklist-driven volumes.

The format is the vendor's, from the "C# Data Management" training deck,
slide 23:

    VI strings always begin with a command instruction:
        <code>;<column size>;<row size>
    Individual channel instructions:
        <volume>;<lead air gap>;<trailing air gap>;<VVP residual volume>
    Example:
        VI;12;8,20.0;10;5,25.4;10;5,36.7;10;5,46.7;10;5,etc.
                 A01      A02      A03      A04
    Dispense is the same except <blowout> instead of <leading air gap>.

and, also from the deck: *"Using a VI string will overwrite any
instructions sent to the pipettor statically."*

So the per-well order is row-major -- A01, A02 ... A12, B01 ... H12 -- and
the header's 12 and 8 are the plate's columns and rows, not a channel count.
`WELLS_96` is that order, and `check_order()` compares it against a real run.

A step reads one of these from a workspace variable, through
``inputDataType = "2"`` and ``inputDataName = ",,;<variable>"``.  That
spelling is not a guess: it is what all 150 worklist-driven steps in the
LO5042 workspace use.  Set the variable with
``mm4_remote_run.ps1 -SetVariable "AspVI=<string>"``.
"""
from __future__ import annotations

ROWS = "ABCDEFGH"
COLUMNS = 12
#: every well of a 96 plate, in the order a VI string lists them
WELLS_96 = [f"{r}{c:02d}" for r in ROWS for c in range(1, COLUMNS + 1)]

ASPIRATE = "VI"
DISPENSE = "VI"


def vi_string(volumes: dict[str, float], *, airgap_or_blowout: float = 0.0,
              trailing_airgap: float = 0.0, residual: float | None = None,
              code: str = ASPIRATE, wells: list[str] | None = None) -> str:
    """One VI string for a 96 plate.

    ``volumes`` maps well to microlitres.  A well left out gets 0, which is
    how a channel is told not to pipette through a VI string: the string
    carries every well, so there is no way to leave one unmentioned.

    For a dispense, ``airgap_or_blowout`` is the blowout, not an air gap.

    ``residual`` is left out by default.  Slide 23 names four fields but
    both of the deck's examples show three (``20.0;10;5``), so three is
    what has actually been seen to work; pass a number to add the fourth.
    """
    wells = WELLS_96 if wells is None else wells
    unknown = sorted(set(volumes) - set(wells))
    if unknown:
        raise KeyError(
            f"not wells of a 96 plate: {unknown}. "
            f"Wells look like A01, not A1."
        )
    parts = [f"{code};{COLUMNS};{len(ROWS)}"]
    for w in wells:
        group = (f"{volumes.get(w, 0.0):g};{airgap_or_blowout:g};"
                 f"{trailing_airgap:g}")
        if residual is not None:
            group += f";{residual:g}"
        parts.append(group)
    return ",".join(parts)


def check_order(logged: dict[str, float], asked: dict[str, float]) -> list[str]:
    """Differences between what a run logged and what the VI string asked.

    Returns one line per disagreeing well, so a wrong well order shows up as
    a list of swaps rather than a single unhelpful "they differ".
    """
    out = []
    for w in WELLS_96:
        want = asked.get(w, 0.0)
        got = logged.get(w)
        if got is None:
            if want:
                out.append(f"{w}: asked {want:g} uL, the run did not move it")
        elif abs(got - want) > 1e-9:
            out.append(f"{w}: asked {want:g} uL, the run moved {got:g} uL")
    for w in sorted(set(logged) - set(WELLS_96)):
        out.append(f"{w}: the run moved it and it is not a 96-plate well")
    return out


def check_capacity(volumes: dict[str, float], *, tip_max_ul: float,
                   airgap_or_blowout: float = 0.0,
                   trailing_airgap: float = 0.0) -> None:
    """Raise if any channel would be asked for more than the tip holds.

    MM4 counts the air gaps toward the tip's maximum, which is easy to miss:
    100 uL in a 100 uL tip fails once a 10 uL leading and 5 uL trailing air
    gap are added.  Seen 2026-12-29 on task 5, where MM4 said

        VVP 'Aspirate(VVP96)' was requested to aspirate more than the
        maximum allowed volume, 100.0 ul, on the following channels: A07

    On an instrument this is a crash, so catch it before the method is
    written rather than after it has been sent.
    """
    headroom = tip_max_ul - airgap_or_blowout - trailing_airgap
    over = {w: v for w, v in volumes.items() if v > headroom}
    if over:
        worst = ", ".join(
            f"{w} {v:g} uL" for w, v in sorted(over.items(), key=lambda kv: -kv[1])[:5]
        )
        raise ValueError(
            f"{len(over)} channel(s) over the {headroom:g} uL a {tip_max_ul:g} uL "
            f"tip has left after a {airgap_or_blowout:g} uL leading and "
            f"{trailing_airgap:g} uL trailing air gap: {worst}"
        )


def from_bits(bits: str, volume: float, *, airgap_or_blowout: float,
              trailing_airgap: float, wells=None) -> str:
    """A VI string from a 96-character 0/1 string and one volume.

    This is the Python side of what ``AGENT_PlateVI.cs`` does in C#. The
    string is what a plate picker returns: one character per well, '1' for a
    well the operator chose.

    **The order is landscape** -- A01..A12, then B01..B12 -- which is the
    order a VI string is written in, and the order ``GenerateVIs.cs`` uses in
    this workspace. It is *not* the order the run log reports channels in,
    which is column by column; building a VI in log order misplaces 88 of 96
    wells with no error at all. See lesson 06.

    A well that was not picked gets 0, which turns that channel off: MM4
    reported 24 channels for a 24-well pick, not 96 with 72 zeros.
    """
    order = WELLS_96 if wells is None else list(wells)
    if len(bits) != len(order):
        raise ValueError(
            f"{len(bits)} characters for {len(order)} wells")
    bad = set(bits) - {"0", "1"}
    if bad:
        raise ValueError(f"not 0 or 1: {''.join(sorted(bad))!r}")
    volumes = {well: (volume if bit == "1" else 0.0)
               for well, bit in zip(order, bits)}
    return vi_string(volumes, airgap_or_blowout=airgap_or_blowout,
                     trailing_airgap=trailing_airgap, wells=order)


def bits_for(picked, wells=None) -> str:
    """The 0/1 string for a set of well names, in landscape order."""
    order = WELLS_96 if wells is None else list(wells)
    chosen = set(picked)
    unknown = sorted(chosen - set(order))
    if unknown:
        raise ValueError(f"no such well(s): {', '.join(unknown)}")
    return "".join("1" if well in chosen else "0" for well in order)


#: The 96 wells read down each column first -- A01, B01 ... H01, A02 ...
#: This is how most scientists number a plate, and how the run log reports
#: channels. It is NOT the order a VI string is written in.
WELLS_96_PORTRAIT = [f"{row}{col:02d}"
                     for col in range(1, 13) for row in "ABCDEFGH"]


def portrait_to_landscape(bits: str) -> str:
    """Re-read a 0/1 string written down the columns as one written across.

    MM4 assigns landscape; most scientists assign portrait. A portrait string
    handed to MM4 unchanged is not an error -- it simply pipettes the wrong
    wells. For three picks it moved A01 where A02 was meant.

    Round trip: ``landscape_to_portrait(portrait_to_landscape(b)) == b``.
    """
    if len(bits) != 96:
        raise ValueError(f"{len(bits)} characters for 96 wells")
    chosen = {well for well, bit in zip(WELLS_96_PORTRAIT, bits) if bit == "1"}
    return "".join("1" if well in chosen else "0" for well in WELLS_96)


def landscape_to_portrait(bits: str) -> str:
    """The other way round, for showing a scientist what was picked."""
    if len(bits) != 96:
        raise ValueError(f"{len(bits)} characters for 96 wells")
    chosen = {well for well, bit in zip(WELLS_96, bits) if bit == "1"}
    return "".join("1" if well in chosen else "0" for well in WELLS_96_PORTRAIT)
