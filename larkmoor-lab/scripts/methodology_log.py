"""Append entries to the methodology workbook. Append-only: it never rebuilds or deletes rows.

The single workbook is larkmoor-lab/docs/Methodology-Workbook.xlsx (started from the workshop's
Methodology-Template.xlsx, which stays blank). Each call adds rows after the last filled row and copies
the formatting of the row two above, so the alternating row shading continues past the template's
pre-formatted rows.

    python3 scripts/methodology_log.py time DATE AREA TOOL GENERATED CHANGED [--hours H]
    python3 scripts/methodology_log.py decision DECISION OPTIONS WHY AI_SUGGESTION FOLLOWED
    python3 scripts/methodology_log.py show

AREA must start with Planning:, Coding:, Testing: or Documentation: so the Tool Usage Summary counts it.
FOLLOWED is Yes, No, Partly or Pending.
"""

import argparse
import sys
from copy import copy
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import PatternFill

WORKBOOK = Path(__file__).resolve().parents[1] / "docs" / "Methodology-Workbook.xlsx"
AREA_PREFIXES = ("Planning:", "Coding:", "Testing:", "Documentation:")
FOLLOWED = ("Yes", "No", "Partly", "Pending")
TO_FILL = PatternFill("solid", fgColor="FFFF00")  # hours the user still has to enter


def next_row(ws) -> int:
    row = 2
    while ws.cell(row, 1).value not in (None, ""):
        row += 1
    return row


def append_row(ws, values: list) -> int:
    row = next_row(ws)
    style_src = row - 2 if row >= 4 else row  # same shading as two rows above
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row, col)
        src = ws.cell(style_src, col)
        cell.font, cell.border, cell.alignment = copy(src.font), copy(src.border), copy(src.alignment)
        cell.fill, cell.number_format = copy(src.fill), src.number_format
        cell.value = value
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("time")
    for name in ("date", "area", "tool", "generated", "changed"):
        t.add_argument(name)
    t.add_argument("--hours", type=float)
    d = sub.add_parser("decision")
    for name in ("decision", "options", "why", "ai_suggestion", "followed"):
        d.add_argument(name)
    sub.add_parser("show")
    args = parser.parse_args()

    wb = load_workbook(WORKBOOK)
    if args.cmd == "show":
        for name in ("Time Log", "Decision Log"):
            print(f"{name}: {next_row(wb[name]) - 2} rows")
        return 0
    if args.cmd == "time":
        if not args.area.startswith(AREA_PREFIXES):
            sys.exit(f"AREA must start with one of {AREA_PREFIXES}")
        ws = wb["Time Log"]
        row = append_row(ws, [args.date, args.hours, args.area, args.tool, args.generated, args.changed])
        ws.cell(row, 2).number_format = "0.0"
        # The hours cell takes the row's shading (from column A); yellow only while hours are missing.
        ws.cell(row, 2).fill = TO_FILL if args.hours is None else copy(ws.cell(row, 1).fill)
    else:
        if args.followed not in FOLLOWED:
            sys.exit(f"FOLLOWED must be one of {FOLLOWED}")
        ws = wb["Decision Log"]
        row = append_row(ws, [args.decision, args.options, args.why, args.ai_suggestion, args.followed])
    wb.save(WORKBOOK)
    print(f"Appended {ws.title} row {row}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
