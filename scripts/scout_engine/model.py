"""Run validation and Step 4 classification (filters, tiers, scoring) from the reference spec."""
from __future__ import annotations

import datetime as dt
import re

from jsonschema import Draft202012Validator

from .common import (CHANNELS, FILTER_REASON, ROLLING, ROOT, TENDER, UNCONFIRMED, is_iso_date, read_json,
                     tender_match, url_norm)

SCHEMA = read_json(ROOT / "config" / "run.schema.json")
# Details whose single uncertainty still allows Tier 2 ("deadline, eligibility or fee").
TIER2_UNCERTAIN_FILTERS = {"F2", "F4", "F6"}


class RunInvalid(ValueError):
    pass


def validate_run(run: dict) -> dict:
    errors = sorted(Draft202012Validator(SCHEMA).iter_errors(run), key=lambda e: list(e.path))
    if errors:
        lines = [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in errors[:20]]
        raise RunInvalid("Run JSON does not match config/run.schema.json:\n" + "\n".join(lines))
    run_day = dt.date.fromisoformat(run["run_id"])
    missing = set(CHANNELS) - {c["channel"] for c in run["coverage"]}
    if missing:
        raise RunInvalid(f"Coverage must record every channel; missing {sorted(missing)}.")
    for row in run["coverage"]:
        if row["status"] != "checked" and not row["note"].strip():
            raise RunInvalid(f"Coverage row '{row['source']}' is {row['status']} but gives no reason.")
    for c in run["candidates"]:
        label = c["name"]
        try:
            url_norm(c["url"])
            for e in c["evidence"]:
                url_norm(e["url"])
        except ValueError as exc:
            raise RunInvalid(f"{label}: {exc}") from None
        if is_iso_date(c["deadline"]):
            deadline = dt.date.fromisoformat(c["deadline"])
            if c["filters"]["F1"] == "pass" and deadline < run_day:
                raise RunInvalid(f"{label}: F1 'pass' but deadline {deadline} is before the run date.")
        fails = [k for k, v in c["filters"].items() if v == "fail"]
        if fails and not c["reason"].strip():
            raise RunInvalid(f"{label}: failed {fails} without a reason.")
        uncertain = ("unknown" in c["filters"].values() or c["deadline"] == UNCONFIRMED
                     or c["score_components"]["verification"] < 15)
        if not fails and c["kind"] == "opportunity" and uncertain and not c["caveats"].strip():
            raise RunInvalid(f"{label}: an unverified detail needs a caveat saying exactly what to confirm.")
    return run


def score(c: dict) -> int:
    return sum(c["score_components"].values())


def classify(c: dict) -> dict:
    """Return a copy with score, tier (1/2/3) and reason_code, following Step 4.

    Tier 3 codes beyond the reference list, used only where the reference leaves a gap:
      LOW-SCORE  - passes every filter but scores below 50 (reference defines tiers only from 50).
      UNVERIFIED - more than one material detail unverified, or an unverifiable non-Tier-2 filter.
      TENDER     - a tender, procurement notice, RFP/RFQ or government "I&T wish" (D14): viAct does not
                   bid for supply contracts through this agent, whatever the filters say.
    """
    c = dict(c)
    c["score"] = score(c)
    fails = [FILTER_REASON[k] for k, v in sorted(c["filters"].items()) if v == "fail"]
    unknown = {k for k, v in c["filters"].items() if v == "unknown"}
    uncertainties = len(unknown) + int(c["deadline"] == UNCONFIRMED)
    c["reason_code"] = ""
    hit = tender_match(c)
    if hit:
        c["tier"], c["reason_code"] = 3, TENDER
        c["reason"] = (f"Tender/procurement, not a programme (D14; matched '{hit}'). "
                       + (c.get("reason") or "")).strip()
    elif c["kind"] == "news":
        c["tier"], c["reason_code"] = 3, "NEWS"
    elif fails:
        c["tier"], c["reason_code"] = 3, ", ".join(fails)
    elif unknown - TIER2_UNCERTAIN_FILTERS or uncertainties > 1:
        c["tier"], c["reason_code"] = 3, "UNVERIFIED"
    elif c["score"] < 50:
        c["tier"], c["reason_code"] = 3, "LOW-SCORE"
    elif uncertainties or c["score"] < 70 or c["score_components"]["verification"] < 15:
        c["tier"] = 2
    else:
        c["tier"] = 1
    return c


def days_left(c: dict, run_day: dt.date) -> int | None:
    if is_iso_date(c["deadline"]):
        return (dt.date.fromisoformat(c["deadline"]) - run_day).days
    return None


def timeline(c: dict, run_day: dt.date) -> str:
    left = days_left(c, run_day)
    if left is not None and left < 14:
        return "⚡ Urgent (<14 days)"
    if left is not None and left <= 30:
        return "⏳ Upcoming (14–30 days)"
    return "🗓 Future (>30 days)"


def priority(c: dict) -> str:
    if c["tier"] == 1:
        return "Critical" if c["score"] >= 85 else "High"
    if c["tier"] == 2:
        return "Medium"
    return "—"


def display_name(c: dict) -> str:
    return ("NEW CYCLE — " if c.get("new_cycle_evidence", "").strip() else "") + c["name"]


def clean_caveats(text: str) -> str:
    """Caveats without a leading 'Confirm on site' that the agent may already have written."""
    return re.sub(r"^[\s⚠\ufe0f]*confirm on site\s*[:.,;\-—–]*\s*", "", (text or "").strip(), flags=re.I).strip()


def remark(c: dict) -> str:
    head = ("✅ Link verified — registration open." if c["tier"] == 1
            else f"⚠ Confirm on site. {clean_caveats(c['caveats'])}".strip())
    parts = [head, f"Organiser: {c['owner']}."]
    if c.get("business_impact"):
        parts.append(c["business_impact"].strip())
    parts.append(c["relevance"].strip())
    parts.append(f"Lookalike: {c['lookalike']}.")
    parts.append(f"Found via: {', '.join(sorted(c['channels']))}.")
    if is_iso_date(c["deadline"]):
        action = f"Apply before {c['deadline']}"
    elif c["deadline"] == ROLLING:
        action = "Apply now (rolling applications)"
    else:
        action = "Confirm the deadline on site, then apply"
    return " ".join(p for p in parts if p) + f" · 🎯 Action: {action}"


def tracker_row(c: dict) -> list[str]:
    """The four production columns: Name | URL | Relevance to viAct | Deadline for submission."""
    relevance = c["relevance"].strip()
    if c.get("tier") == 2 and c.get("caveats", "").strip():
        relevance = f"⚠ Confirm on site: {clean_caveats(c['caveats'])} — {relevance}"
    return [display_name(c), c["url"], relevance, c["deadline"]]


def reference_row(c: dict, run_day: dt.date) -> list:
    """The 13 reference columns (Step 5A), kept in the records workbook."""
    source = "Events" if c.get("kind") == "event" else "Programs & Awards"
    return [display_name(c), source, c.get("place", ""), c.get("type", ""), c["deadline"], c["score"],
            priority(c), c.get("business_impact", ""), c.get("engagement_type", ""), c["owner"],
            timeline(c, run_day), c["url"], remark(c)]


def rank_key(c: dict):
    deadline = c["deadline"] if is_iso_date(c["deadline"]) else "9999-12-31"
    return (c["tier"], -c["score"], deadline, c["name"].casefold())
