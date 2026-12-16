"""Read-only extraction from an xlsx export of the master 'viAct BD Intelligence' sheet.

Per the team's decision, the master is NOT used for deduplication (the tracker starts fresh).
It is used only for: learned reviewer rules (Step 1 LEARNED RULES), CALENDAR items for C6 and
SIGNALS for C3. The master is never written to; this module only reads a local export.
"""
from __future__ import annotations

import datetime as dt
import re

from openpyxl import load_workbook

from .common import sha256_file

TABS = ["Master Report", "Programs & Awards", "Events", "Wishlist", "Master Report Archive"]
EVENT_TYPES = re.compile(r"conference|summit|expo|exhibition|forum|congress|festival|trade show", re.I)
# Reviewer remarks -> Step 4 reason codes. Order matters: first match wins.
RULE_CATEGORIES = [
    ("DUPLICATE", re.compile(r"already (appl|shared|submitted)", re.I)),
    ("NEWS", re.compile(r"\bnews\b|article", re.I)),
    ("NOT-OPEN", re.compile(r"closed|next cycle|not open|expired|passed|date over|deadline (over|end)|"
                            r"no active|not currently accept", re.I)),
    ("FEE", re.compile(r"\bpaid\b|\bfee|cost|ticket|sponsor|pay\b|price|\$\s?\d", re.I)),
    ("TRAVEL", re.compile(r"fly|travel|in[- ]person|relocat|on[- ]site|commitment|participation", re.I)),
    ("EARLY-STAGE", re.compile(r"early|pre-?seed|seed stage|student|founded after|idea stage|"
                               r"start ?ups\b|prototype", re.I)),
    ("ENTITY", re.compile(r"entity|incorporat|us[- ]only|eu[- ]only|resident|citizen|local company|"
                          r"target (country|market|region)|country|geograph|gdpr|\bbased\b|specific for", re.I)),
    ("THEME", re.compile(r"rel\w*v[ae]nt|theme|not (a )?fit|fintech|health|unrelated|generic|r&d|"
                         r"different field|academic", re.I)),
    ("ACCESS", re.compile(r"cannot access|not working|link not found|not found", re.I)),
]
SIGNAL_PATTERN = re.compile(
    r"partner|innovation (lab|hub|centre|center)|\bcvc\b|corporate venture|venture[- ]client|"
    r"startup (program|programme|initiative)|open innovation|launch", re.I)


def _rows(ws):
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows, ())]
    for row in rows:
        values = ["" if v is None else (v.date().isoformat() if isinstance(v, dt.datetime) else str(v).strip())
                  for v in row]
        if any(values):
            yield {h or f"col{i}": (values[i] if i < len(values) else "") for i, h in enumerate(header)}


def _col(row: dict, *names: str) -> str:
    for n in names:
        if row.get(n):
            return row[n]
    return ""


def categorise(remark: str) -> str:
    for code, pattern in RULE_CATEGORIES:
        if pattern.search(remark or ""):
            return code
    return "OTHER"


def extract(xlsx_path, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    missing = [t for t in TABS if t not in wb.sheetnames]
    if missing:
        raise RuntimeError(f"Master export is missing expected tabs {missing}; refusing to guess.")
    tabs = {t: list(_rows(wb[t])) for t in TABS if t != "Master Report Archive"}  # archive: dedup only

    rules, calendar, signals, applied = [], [], [], []
    for row in tabs["Master Report"]:
        # Reference: Master Report columns P (Status), Q (Passed to), R (Remarks).
        status, remark, name = _col(row, "Status"), _col(row, "Remarks"), _col(row, "Name")
        if not name:
            continue
        item = {"name": name, "type": _col(row, "Type"), "url": _col(row, "Official Link"),
                "status": status, "remark": remark, "tab": "Master Report"}
        low = status.lower()
        if low in ("rejected", "skip") and remark:
            rules.append({**item, "category": categorise(remark)})
        if low.startswith("applied") or low.startswith("passed"):
            applied.append(item)
        if low == "monitor" or re.search(r"closed|next cycle", remark, re.I):
            calendar.append({**item, "estimate": "", "basis": f"Master Report status '{status}': {remark}"})
        if remark.strip().lower() == "news" or SIGNAL_PATTERN.search(f"{name} {remark}"):
            if low != "applied":
                signals.append(item)

    for row in tabs["Wishlist"]:
        name, estimate = _col(row, "Name"), _col(row, "Next Cycle Estimate")
        if name and estimate:
            calendar.append({"name": name, "type": _col(row, "Type"), "url": _col(row, "Official Link"),
                             "status": "Wishlist", "remark": _col(row, "Remark"), "tab": "Wishlist",
                             "estimate": estimate, "basis": f"Wishlist Next Cycle Estimate {estimate}"})

    for tab in ("Programs & Awards", "Events"):
        for row in tabs[tab]:
            name, remark = _col(row, "Name"), _col(row, "Remark")
            if name and (_col(row, "Type").lower().startswith("media") or re.search(r"\bnews\b", remark, re.I)):
                signals.append({"name": name, "type": _col(row, "Type"), "url": _col(row, "Official Link"),
                                "status": "", "remark": remark, "tab": tab})

    for item in calendar:
        item["category"] = "event" if EVENT_TYPES.search(item["type"]) else "programme"

    summary = {}
    for r in rules:
        summary[r["category"]] = summary.get(r["category"], 0) + 1
    return {
        "source_sha256": sha256_file(xlsx_path),
        "extracted_on": today.isoformat(),
        "row_counts": {t: len(v) for t, v in tabs.items()},
        "note": "Master used read-only for reviewer rules, calendar (C6) and signals (C3); NOT for dedup.",
        "rule_summary": dict(sorted(summary.items())),
        "rules": rules,
        "calendar": _unique(calendar),
        "signals": _unique(signals),
        "previously_applied": applied,
    }


def _unique(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        key = re.sub(r"\W+", " ", it["name"].casefold()).strip()
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out
