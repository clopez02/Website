"""Read and write Method Manager 4 ``.met`` files.

A ``.met`` is plain XML written by SharpSerializer (``Polenter.SharpSerializer.dll``
ships with MM4).  The root is a ``MethodManager.Data.Dto.MethodDto`` holding two
collections, ``Steps`` and ``WorktableResourceMaps``, and a flat list of simple
properties.  Nothing is packed or checksummed, so a method can be read and
written as text.  Verified against the LO5042 workspace on 2026-12-29.

Every step is::

    <Complex>
      <Properties>
        <Simple name="DeviceId"    value="<guid of a device in Workspace.config>" />
        <Simple name="CommandId"   value="<guid of the command>" />
        <Simple name="CommandName" value="Aspirate(VVP96)" />
        <Simple name="Enabled"     value="True" />
        <Simple name="EstimateTime" value="0" />
        <Dictionary name="Parameters">
          <Items>
            <Item>
              <Simple value="<parameter name>" />
              <Simple type="System.String, mscorlib" value="<value>" />
            </Item>
            ...

MM4 keys a command by ``CommandId``; ``CommandName`` is the label.  The parameter
names and the ``type`` of each value are per command -- see
``reference/commands.md``, which ``harvest_commands.py`` generates.

This module does no validation of its own.  MM4's resource validation is the
judge of whether a method loads, and the run log in the workspace's ``Output``
folder is the judge of what it did.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# SharpSerializer writes these .NET type names into each value.
TYPE_STRING = "System.String, mscorlib"
TYPE_BOOL = "System.Boolean, mscorlib"
TYPE_INT = "System.Int32, mscorlib"
TYPE_DOUBLE = "System.Double, mscorlib"
TYPE_GUID = "System.Guid, mscorlib"

ROOT_TYPE = "MethodManager.Data.Dto.MethodDto, MethodManager.Data"

# The properties a MethodDto carries besides its two collections, in the order
# MM4 writes them, with the value MM4 uses for a method that does nothing
# special.  Taken from "Reagent Drain.met".
METHOD_DEFAULTS: list[tuple[str, str]] = [
    ("Name", ""),
    ("UserPermission", "False"),
    ("SubMethodOnly", "False"),
    ("Description", ""),
    ("PlateIndex", "-1"),
    ("PlateName", ""),
    ("ScheduleID", ""),
    ("SendEmailNotification", "False"),
    ("UseGlobalEmailSettings", "True"),
    ("Sender", ""),
    ("SMTPServer", ""),
    ("SMTPPort", "587"),
    ("SMTPUser", ""),
    ("SMTPPassword", ""),
    ("SMTPEnableSsl", "True"),
    ("NotificationInTestMode", "False"),
    ("NotificationStart", "False"),
    ("NotificationPauseOrError", "False"),
    ("NotificationFinish", "False"),
    ("Recipients", ""),
    ("UsesLinks", "False"),
    ("HasCompleteWT", "False"),
]


@dataclass
class Step:
    """One step of a method."""

    command_name: str
    command_id: str
    device_id: str
    parameters: dict[str, tuple[str, str]] = field(default_factory=dict)
    """``name -> (dotnet type, value)``.  The type matters: MM4 reads it."""
    enabled: bool = True
    estimate_time: str = "0"

    def param(self, name: str, default: str | None = None) -> str | None:
        """The value of one parameter, without its type."""
        hit = self.parameters.get(name)
        return hit[1] if hit else default

    def ensure_vid(self) -> bool:
        """Give the step the ``VID`` parameter MM4 would add on save.

        MM4 writes ``VID`` on every step, always equal to that step's own
        ``CommandId``.  Methods in the LO5042 workspace carry it only
        patchily -- 3 of the 11 steps of ``Reagent Drain.met`` had it -- so
        opening one in MM4 and saving it adds the rest.  Setting it here
        means our file and MM4's save of it are the same file.

        Returns True if it added one.  Never changes a ``VID`` that is
        already there, even a surprising one: see
        ``lessons/02-what-mm4-changes-on-save.md``.
        """
        if "VID" in self.parameters:
            return False
        self.parameters["VID"] = (TYPE_GUID, self.command_id)
        return True


@dataclass
class Method:
    """A whole ``.met`` file."""

    steps: list[Step] = field(default_factory=list)
    properties: dict[str, str] = field(default_factory=dict)
    worktable_maps: list[ET.Element] = field(default_factory=list)
    """Kept as elements.  The resource map is written by MM4's worktable editor
    and names labware by Id; a method whose map names labware the workspace has
    no definition for fails MM4's resource validation and will not load."""

    only_properties: set[str] | None = None
    """Which properties to write, when the method came from a file.  Older
    methods in the LO5042 workspace have no ``UsesLinks`` or ``HasCompleteWT``,
    and a method that is read and written again should come back the same, so
    the writer does not invent properties the file did not have.  ``None``, the
    value for a method built from nothing, writes the whole of
    ``METHOD_DEFAULTS``."""

    # ---------------------------------------------------------------- reading

    @classmethod
    def read(cls, path: str | Path) -> "Method":
        root = ET.parse(str(path)).getroot()
        props_el = root.find("Properties")
        if props_el is None:
            raise ValueError(f"{path}: no <Properties> under the root")

        properties = {
            s.attrib.get("name", ""): s.attrib.get("value", "")
            for s in props_el.findall("Simple")
        }

        steps: list[Step] = []
        steps_el = props_el.find("Collection[@name='Steps']")
        if steps_el is not None:
            items = steps_el.find("Items")
            for comp in list(items) if items is not None else []:
                step = _read_step(comp)
                if step is not None:
                    steps.append(step)

        maps_el = props_el.find("Collection[@name='WorktableResourceMaps']")
        maps: list[ET.Element] = []
        if maps_el is not None:
            map_items = maps_el.find("Items")
            if map_items is not None:
                maps = list(map_items)

        return cls(
            steps=steps,
            properties=properties,
            worktable_maps=maps,
            only_properties=set(properties),
        )

    # ---------------------------------------------------------------- writing

    def write(self, path: str | Path) -> None:
        """Write the method.  MM4's own files are UTF-8 with a BOM and CRLF, and
        this keeps both; nothing has been tested that says it must, but matching
        what MM4 writes removes one variable."""
        xml = self.to_xml()
        Path(path).write_bytes(b"\xef\xbb\xbf" + xml.replace("\n", "\r\n").encode("utf-8"))

    def to_xml(self) -> str:
        out: list[str] = [f'<Complex name="Root" type="{ROOT_TYPE}">', "  <Properties>"]

        written: set[str] = set()
        collections_written = False
        for name, default in METHOD_DEFAULTS:
            if self.only_properties is not None and name not in self.only_properties:
                continue
            value = self.properties.get(name, default)
            out.append(f'    <Simple name="{name}" value="{_esc(value)}" />')
            written.add(name)
            if name == "Name":
                collections_written = True
                out.append(f'    <Collection name="Steps">')
                out.append("      <Properties>")
                out.append(f'        <Simple name="Capacity" value="{max(len(self.steps), 4)}" />')
                out.append("      </Properties>")
                out.append("      <Items>")
                for step in self.steps:
                    out.extend(_write_step(step, indent=8))
                out.append("      </Items>")
                out.append("    </Collection>")
                out.append('    <Collection name="WorktableResourceMaps">')
                out.append("      <Properties>")
                out.append('        <Simple name="Capacity" value="0" />')
                out.append("      </Properties>")
                out.append("      <Items>")
                for el in self.worktable_maps:
                    out.append(_indent(ET.tostring(el, encoding="unicode").rstrip(), 8))
                out.append("      </Items>")
                out.append("    </Collection>")

        if not collections_written:
            raise ValueError("a method must carry a Name property, before its collections")

        for name, value in self.properties.items():
            if name not in written:
                out.append(f'    <Simple name="{name}" value="{_esc(value)}" />')

        out.append("  </Properties>")
        out.append("</Complex>")
        return "\n".join(out) + "\n"

    # ---------------------------------------------------------------- reading aids

    def settle(self) -> list[str]:
        """Make the file what MM4 would write, so its save changes nothing.

        MM4 does two things to a method it saves that our writer did not:

        1. It fills in each step's ``VID`` with that step's ``CommandId``.
        2. It clears ``Name``.  **A method's identity is its filename**, not
           that property; every method in the LO5042 workspace has ``Name``
           empty, including ones with names in the editor.

        Call this on a method we authored, before writing it, and MM4's own
        save gives the bytes back unchanged -- shown on 2026-12-29, see
        ``lessons/02-what-mm4-changes-on-save.md``.  Do **not** call it when
        the point is to round-trip someone else's file untouched: it would
        add ``VID`` to steps that did not have one.

        Returns a list of what it changed, for a caller that wants to say.
        """
        changed = []
        added = sum(1 for step in self.steps if step.ensure_vid())
        if added:
            changed.append(f"added VID to {added} step(s)")
        if self.properties.get("Name"):
            changed.append(f"cleared Name (was {self.properties['Name']!r})")
            self.properties["Name"] = ""
        return changed

    def summary(self) -> str:
        lines = [f"{len(self.steps)} steps"]
        depth = 0
        for i, s in enumerate(self.steps):
            if s.command_name in ("End If", "Loop Until", "End Section"):
                depth = max(0, depth - 1)
            mark = "" if s.enabled else "  (disabled)"
            lines.append(f"{i:4d} {'  ' * depth}{s.command_name}{mark}")
            if s.command_name in ("If", "Begin Loop", "Section", "Else"):
                depth += 1
        return "\n".join(lines)


def _read_step(comp: ET.Element) -> Step | None:
    props = comp.find("Properties")
    if props is None:
        return None
    simple = {s.attrib.get("name"): s.attrib.get("value", "") for s in props.findall("Simple")}
    if "CommandName" not in simple:
        return None

    parameters: dict[str, tuple[str, str]] = {}
    dictionary = props.find("Dictionary[@name='Parameters']")
    if dictionary is not None:
        items = dictionary.find("Items")
        for item in list(items) if items is not None else []:
            pair = item.findall("Simple")
            if len(pair) >= 2:
                key = pair[0].attrib.get("value", "")
                parameters[key] = (
                    pair[1].attrib.get("type", TYPE_STRING),
                    pair[1].attrib.get("value", ""),
                )

    return Step(
        command_name=simple.get("CommandName", ""),
        command_id=simple.get("CommandId", ""),
        device_id=simple.get("DeviceId", ""),
        parameters=parameters,
        enabled=simple.get("Enabled", "True") == "True",
        estimate_time=simple.get("EstimateTime", "0"),
    )


def _write_step(step: Step, indent: int) -> list[str]:
    pad = " " * indent
    out = [f"{pad}<Complex>", f"{pad}  <Properties>"]
    out.append(f'{pad}    <Simple name="DeviceId" value="{step.device_id}" />')
    out.append(f'{pad}    <Simple name="CommandId" value="{step.command_id}" />')
    out.append(f'{pad}    <Simple name="CommandName" value="{_esc(step.command_name)}" />')
    out.append(f'{pad}    <Simple name="Enabled" value="{"True" if step.enabled else "False"}" />')
    out.append(f'{pad}    <Simple name="EstimateTime" value="{step.estimate_time}" />')
    out.append(f'{pad}    <Dictionary name="Parameters">')
    out.append(f"{pad}      <Items>")
    for name, (dotnet_type, value) in step.parameters.items():
        out.append(f"{pad}        <Item>")
        out.append(f'{pad}          <Simple value="{_esc(name)}" />')
        out.append(f'{pad}          <Simple type="{dotnet_type}" value="{_esc(value)}" />')
        out.append(f"{pad}        </Item>")
    out.append(f"{pad}      </Items>")
    out.append(f"{pad}    </Dictionary>")
    out.append(f"{pad}  </Properties>")
    out.append(f"{pad}</Complex>")
    return out


def _esc(value: Any) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _indent(xml: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line for line in xml.splitlines())


if __name__ == "__main__":  # pragma: no cover
    import sys

    if len(sys.argv) < 2:
        raise SystemExit("usage: met.py <method.met>")
    print(Method.read(sys.argv[1]).summary())
