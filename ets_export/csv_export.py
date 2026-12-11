"""ETS6 group address CSV writer.

ASSUMPTIONS about the ETS6 format (see README.md, verify against an ETS6
"Export group addresses" file before relying on it):

* Format "3/1" (default): header
  ``"Main","Middle","Sub","Address","Central","Unfiltered","Description","DatapointType","Security"``.
  A main range row carries the name in column 1 and ``N/-/-``, a middle range
  row the name in column 2 and ``N/M/-``, and every group address its name in
  column 3. This is the layout ETS writes when exporting "CSV, 3/1".
* Format "1/1": header
  ``"Group name","Address","Central","Unfiltered","Description","DatapointType","Security"``.
* All fields quoted, CRLF line endings, UTF-8 with BOM (ETS detects it).
* DPTs written as ``DPST-<main>-<sub>`` (``1.001`` -> ``DPST-1-1``), or
  ``DPT-<main>`` when there is no subtype.
* Security ``Auto``; Central / Unfiltered left empty.
"""

from __future__ import annotations

import csv
import io
from typing import Literal

from .generator import GroupAddressPlan

Separator = Literal[",", ";", "\t"]
Layout = Literal["3/1", "1/1"]

HEADER_3_1 = [
    "Main", "Middle", "Sub", "Address", "Central", "Unfiltered",
    "Description", "DatapointType", "Security",
]
HEADER_1_1 = [
    "Group name", "Address", "Central", "Unfiltered",
    "Description", "DatapointType", "Security",
]


def ets_dpt(dpt: str) -> str:
    """Convert "1.001" -> "DPST-1-1" and "9" -> "DPT-9"."""
    dpt = dpt.strip()
    if not dpt:
        return ""
    if "." in dpt:
        main, sub = dpt.split(".", 1)
        return f"DPST-{int(main)}-{int(sub)}"
    return f"DPT-{int(dpt)}"


def _rows(plan: GroupAddressPlan, layout: Layout) -> list[list[str]]:
    rows: list[list[str]] = []
    current_main: int | None = None
    current_middle: tuple[int, int] | None = None
    for ga in plan.addresses:
        if ga.main != current_main:
            current_main = ga.main
            current_middle = None
            name = plan.main_names.get(ga.main, f"Main {ga.main}")
            addr = f"{ga.main}/-/-"
            rows.append(
                [name, "", "", addr, "", "", "", "", ""]
                if layout == "3/1"
                else [name, addr, "", "", "", "", ""]
            )
        if (ga.main, ga.middle) != current_middle:
            current_middle = (ga.main, ga.middle)
            name = plan.middle_names.get(current_middle, f"Middle {ga.middle}")
            addr = f"{ga.main}/{ga.middle}/-"
            rows.append(
                ["", name, "", addr, "", "", "", "", ""]
                if layout == "3/1"
                else [name, addr, "", "", "", "", ""]
            )
        tail = ["", "", ga.description, ets_dpt(ga.dpt), "Auto"]
        rows.append(
            ["", "", ga.name, ga.address, *tail]
            if layout == "3/1"
            else [ga.name, ga.address, *tail]
        )
    return rows


def export_group_addresses_csv(
    plan: GroupAddressPlan,
    *,
    layout: Layout = "3/1",
    separator: Separator = ",",
) -> str:
    """Return the CSV text (without BOM). Use ``to_bytes`` for the download."""
    buf = io.StringIO()
    writer = csv.writer(
        buf, delimiter=separator, quoting=csv.QUOTE_ALL, lineterminator="\r\n"
    )
    writer.writerow(HEADER_3_1 if layout == "3/1" else HEADER_1_1)
    writer.writerows(_rows(plan, layout))
    return buf.getvalue()


def to_bytes(csv_text: str) -> bytes:
    """UTF-8 with BOM so ETS (and Excel) read accents correctly."""
    return csv_text.encode("utf-8-sig")
