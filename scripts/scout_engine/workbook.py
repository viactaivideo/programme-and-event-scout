"""Excel outputs: the 4-column tracker and the multi-tab records workbook (viAct brand colours)."""
from __future__ import annotations

import datetime as dt
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .common import REFERENCE_HEADERS, TRACKER_HEADERS, is_iso_date
from .model import reference_row, tracker_row

BLACK, ORANGE, TEAL, BLUE, ZEBRA = "000000", "F26B42", "5FC4B3", "4A9ED7", "F4F6F7"
FONT = "Arial"  # Jost/Oxanium are not available in Excel; Arial is the brand-safe fallback.


def _text(cell, value):
    """Write untrusted text as a literal string so it can never become a formula."""
    cell.value = "" if value is None else str(value)
    cell.data_type = "s"


def _sheet(ws, headers, rows, widths, link_cols=(), date_cols=()):
    for j, h in enumerate(headers, 1):
        cell = ws.cell(1, j, h)
        cell.fill = PatternFill("solid", fgColor=BLACK)
        cell.font = Font(name=FONT, size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = widths[j - 1] if j <= len(widths) else 18
    ws.cell(1, 1).fill = PatternFill("solid", fgColor=ORANGE)
    ws.row_dimensions[1].height = 24
    for i, row in enumerate(rows, 2):
        for j, value in enumerate(row, 1):
            cell = ws.cell(i, j)
            if j in date_cols and isinstance(value, str) and is_iso_date(value):
                cell.value = dt.date.fromisoformat(value)
                cell.number_format = "dd mmm yyyy"
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.value = value
            else:
                _text(cell, value)
            is_link = j in link_cols and isinstance(value, str) and value.startswith(("http://", "https://"))
            if is_link:
                cell.hyperlink = value
            cell.font = Font(name=FONT, size=10, color=BLUE if is_link else "1A1A1A", underline="single" if is_link else None)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if i % 2 == 1:
                cell.fill = PatternFill("solid", fgColor=ZEBRA)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(rows) + 1)}"
    ws.sheet_view.showGridLines = False


NEW_MARK = "[NEW] "


def tracker_bytes(entries: list[dict], current_run: str | None = None) -> bytes:
    """Main worksheet with EXACTLY: Name | URL | Relevance to viAct | Deadline for submission.

    Rows first added by `current_run` carry a "[NEW] " prefix in the Name column so the team can
    spot this run's additions at a glance. The prefix is recomputed on every run, so the next run's
    workbook marks only its own additions and the earlier rows appear without it.
    """
    rows = []
    for e in entries:
        row = tracker_row(e)
        if current_run and e.get("first_run") == current_run:
            row[0] = NEW_MARK + row[0]
        rows.append(row)
    wb = Workbook()
    ws = wb.active
    ws.title = "Opportunities"
    _sheet(ws, TRACKER_HEADERS, rows, [44, 52, 90, 24], link_cols={2}, date_cols={4})
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def sheet_text(value) -> str:
    """A cell value for the Sheets connector. The connector parses input like the Sheets UI, so text
    that looks like a formula, number or date gets a leading apostrophe and stays literal text. ISO
    deadlines are left bare on purpose so the sheet stores them as real dates."""
    text = "" if value is None else str(value)
    if is_iso_date(text):
        return text
    if text[:1] in ("=", "+", "-", "@", "'") or re.fullmatch(r"[\d.,/: ]+", text or " "):
        return "'" + text
    return text


def tracker_values(entries: list[dict], current_run: str | None = None) -> list[list[str]]:
    """The tracker as a 2-D array for Sheets `update_values`: header row plus one row per entry,
    same columns and the same [NEW] marking as `tracker_bytes`."""
    rows = [list(TRACKER_HEADERS)]
    for e in entries:
        row = tracker_row(e)
        if current_run and e.get("first_run") == current_run:
            row[0] = NEW_MARK + row[0]
        rows.append([sheet_text(v) for v in row])
    return rows


def records_bytes(state: dict) -> bytes:
    """Persistent records: scoring, eligibility, rejections, evidence, upcoming, learning, runs."""
    entries = sorted(state["entries"].values(), key=lambda e: e["seq"])
    rejections = sorted(state["rejections"].values(), key=lambda r: (r["last_run"], r["name"].casefold()),
                        reverse=True)
    decided = entries + rejections
    wb = Workbook()

    ws = wb.active
    ws.title = "Scoring"
    rows = []
    for c in decided:
        day = dt.date.fromisoformat(c.get("last_seen_run") or c.get("last_run") or c["first_run"])
        sc = c["score_components"]
        rows.append([c.get("first_run", ""), f"Tier {c['tier']}", *reference_row(c, day),
                     sc["engagement"], sc["theme"], sc["geography"], sc["verification"], sc["effort"]])
    _sheet(ws, ["First run", "Tier", *REFERENCE_HEADERS, "Engagement (30)", "Theme (25)", "Geography (20)",
                "Verification (15)", "Effort (10)"], rows,
           [12, 8, 40, 16, 18, 22, 16, 10, 10, 40, 22, 24, 20, 45, 90], link_cols={14}, date_cols={7})

    ws = wb.create_sheet("Eligibility")
    _sheet(ws, ["Name", "Owner", "Edition", "F1 Open", "F2 Stage", "F3 Theme", "F4 Free", "F5 Travel",
                "F6 Entity", "F7 Not duplicate", "Tier", "Reason code", "Reason / caveat"],
           [[c["name"], c["owner"], c["edition"], *[c["filters"][f"F{i}"] for i in range(1, 8)], c["tier"],
             c.get("reason_code", ""), c.get("reason") or c.get("caveats", "")] for c in decided],
           [40, 24, 12, 9, 9, 9, 9, 9, 9, 12, 6, 16, 70])

    ws = wb.create_sheet("Rejections")
    _sheet(ws, ["Last run", "First run", "Name", "Owner", "Reason code", "Reason", "Expected opening", "URL"],
           [[r["last_run"], r["first_run"], r["name"], r["owner"], r["reason_code"], r.get("reason", ""),
             r.get("expected_opening", ""), r["url"]] for r in rejections],
           [12, 12, 40, 24, 16, 70, 20, 50], link_cols={8})

    ws = wb.create_sheet("Evidence")
    ev_rows = []
    for c in decided:
        for e in c["evidence"]:
            ev_rows.append([c["name"], f"Tier {c['tier']}", ", ".join(c["channels"]), e["url"], e["finding"],
                            c.get("deadline_note", "")])
    _sheet(ws, ["Name", "Tier", "Found via", "Source URL", "Finding", "Deadline note"], ev_rows,
           [40, 8, 12, 50, 80, 30], link_cols={4})

    ws = wb.create_sheet("Upcoming")
    up = sorted(state["upcoming"].values(), key=lambda u: u["expected_opening"])
    _sheet(ws, ["Name", "Owner", "Expected opening", "URL", "Basis", "First seen", "Last seen"],
           [[u["name"], u["owner"], u["expected_opening"], u["url"], u["basis"], u["first_seen"], u["last_seen"]]
            for u in up], [40, 24, 18, 50, 60, 12, 12], link_cols={4})

    ws = wb.create_sheet("Learning")
    learn = state["learning"]
    l_rows = [["Reviewer rule (master)", r.get("category", ""), r["name"], r["remark"], r.get("url", "")]
              for r in learn.get("master_rules", {}).get("rules", [])]
    l_rows += [["Suggested programme owner", o["run_id"], f"{o['owner']} — {o['programme']}", o["why"], o["url"]]
               for o in learn["suggested_owners"]]
    l_rows += [["Signal (company to watch)", s["run_id"], s["company"], s["signal"], s["url"]]
               for s in learn["signals"]]
    l_rows += [["Source repeatedly unreadable", f"{v['count']}x (last {v['last_run']})", k, v["last_note"], ""]
               for k, v in sorted(learn["blocked_sources"].items(), key=lambda kv: -kv[1]["count"])]
    _sheet(ws, ["Kind", "Category / run", "Item", "Detail", "URL"], l_rows, [26, 22, 44, 80, 50], link_cols={5})

    ws = wb.create_sheet("Runs")
    _sheet(ws, ["Run", "Mode", "Status", "Candidates", "New T1", "New T2", "Tier 3", "Already tracked",
                "Deadline updates", "Sources checked", "Partial", "Inaccessible", "Not worked",
                "Email message id"],
           [[r["run_id"], r["mode"], r["status"], r["counts"]["candidates"], r["counts"]["tier1"],
             r["counts"]["tier2"], r["counts"]["tier3"], r["counts"]["already_tracked"], r["counts"]["updated"],
             r["coverage"]["checked"], r["coverage"]["partial"], r["coverage"]["inaccessible"],
             r["coverage"]["not-worked"], r.get("message_id", "")]
            for r in sorted(state["runs"].values(), key=lambda r: r["run_id"], reverse=True)],
           [12, 11, 13, 11, 8, 8, 8, 14, 14, 14, 9, 12, 11, 30])

    latest = state.get("coverage_latest") or {"run_id": "", "rows": [], "limitations": []}
    ws = wb.create_sheet("Coverage")
    _sheet(ws, ["Run", "Channel", "Source / query", "Status", "Items", "Note"],
           [[latest["run_id"], r["channel"], r["source"], r["status"], r["items"], r["note"]]
            for r in latest["rows"]]
           + [[latest["run_id"], "—", "Limitation", "", "", x] for x in latest["limitations"]],
           [12, 9, 50, 13, 7, 90])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
