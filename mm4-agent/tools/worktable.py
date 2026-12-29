"""Build a method's worktable resource map, from the workspace's own labware.

A pipetting step names a plate by the name it has **on the worktable**
(``plate="Source_Res"``), not by its labware type.  That name comes from the
method's ``WorktableResourceMaps``, so a method that pipettes needs a map with
labware in it -- unlike the map-less methods of task 2.

Every Id here is **read from the workspace's own config files**, never
invented.  That is the whole point of this module: a map naming an Id the
workspace has no definition for makes MM4 refuse the entire method, which is
how `NGS Multiple Column Types_GN.met` broke on 2026-12-29.

    from worktable import Workspace, Placement
    ws = Workspace(r"C:\\MethodManager4\\Workspaces\\LO5042")
    m.worktable_maps = [ws.resource_map([
        Placement("Loc_01", "Source_Res", "Reservoir"),
        Placement("Loc_02", "Dest_Plate", "96 Well Plate"),
    ])]

Keep a generated method's map as small as it can be.  Labware in the map is
what ties a method to one machine's deck; see
``lessons/03-a-method-from-nothing.md``.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass

CONFIGS = (
    "User.Labware.config",
    "User.TipboxType.config",
    "User.TipType.config",
    "User.WasteType.config",
)

MAP_TYPE = "MethodManager.Core.Domain.MMWorktableResourceMap, MethodManager.Core"
STACKS_TYPE = (
    "System.Collections.Generic.List`1"
    "[[MethodManager.Core.Domain.MMLabwareStack, MethodManager.Core]], mscorlib"
)


@dataclass(frozen=True)
class Labware:
    name: str
    id: str
    category: str


@dataclass(frozen=True)
class Placement:
    """One piece of labware at one deck location.

    ``name`` is what the method's steps will call it -- the ``plate``
    parameter of an Aspirate or Dispense.  ``labware`` is the type's name as
    the workspace defines it.
    """

    location: str
    name: str
    labware: str
    barcode: str = ""


class Workspace:
    """The labware a workspace defines, and maps built only from it."""

    def __init__(self, path: str, worktable: str = "Left", device: str = "Lynx") -> None:
        self.path = path
        self.worktable = worktable
        self.device = device
        self.labware: dict[str, Labware] = {}
        for filename in CONFIGS:
            full = os.path.join(path, filename)
            if not os.path.exists(full):
                continue
            for element in ET.parse(full).getroot():
                name = element.findtext("Name")
                ident = element.findtext("Id")
                category = element.findtext("Category") or ""
                if name and ident and category not in ("", "None"):
                    self.labware[name] = Labware(name, ident, category)

    def define(self, name: str) -> Labware:
        """The workspace's definition, or a readable error naming the choices."""
        if name not in self.labware:
            raise KeyError(
                f"the workspace defines no labware called {name!r}. "
                f"It defines: {', '.join(sorted(self.labware))}"
            )
        return self.labware[name]

    def resource_map(self, placements: list[Placement]) -> ET.Element:
        """One ``MMWorktableResourceMap`` holding exactly these placements.

        Only the locations used are listed.  MM4's own save lists all 66 of
        them, empty, but it accepts and runs a map with fewer -- a location
        MM4 knows about and the map does not simply holds nothing.
        """
        seen: set[str] = set()
        for placement in placements:
            if placement.location in seen:
                raise ValueError(f"two placements at {placement.location!r}")
            seen.add(placement.location)
            self.define(placement.labware)

        root = ET.Element("Complex", {"type": MAP_TYPE})
        properties = ET.SubElement(root, "Properties")

        stacks = ET.SubElement(
            properties, "Collection", {"name": "ResourceStacks", "type": STACKS_TYPE}
        )
        _capacity(stacks, 128)
        stack_items = ET.SubElement(stacks, "Items")

        for placement in placements:
            stack = ET.SubElement(stack_items, "Complex")
            stack_props = ET.SubElement(stack, "Properties")
            elems = ET.SubElement(stack_props, "Collection", {"name": "LabwareStackElems"})
            _capacity(elems, 4)
            elem_items = ET.SubElement(elems, "Items")

            definition = self.define(placement.labware)
            elem = ET.SubElement(elem_items, "Complex")
            elem_props = ET.SubElement(elem, "Properties")
            _simple(elem_props, "Name", placement.name)
            _simple(elem_props, "BarcodeId", placement.barcode)
            _simple(elem_props, "LabwareName", definition.name)
            _simple(elem_props, "LabwareId", definition.id)
            _simple(elem_props, "Category", definition.category)

            _simple(stack_props, "LocationName", placement.location)

        _simple(properties, "WorktableName", self.worktable)
        _simple(properties, "DeviceName", self.device)
        _simple(properties, "IsRuntime", "False")
        _simple(properties, "UseLinks", "False")
        return root


def _simple(parent: ET.Element, name: str, value: str) -> None:
    ET.SubElement(parent, "Simple", {"name": name, "value": value})


def _capacity(parent: ET.Element, value: int) -> None:
    props = ET.SubElement(parent, "Properties")
    _simple(props, "Capacity", str(value))
