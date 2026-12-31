"""D15: the team's own task sheet ("Events Task Assigned") says what viAct has already applied for.

Read-only. `extract` keeps only the columns the dedup needs (name, URL, status, deadline, assignee)
and drops everything else, in particular free-text remarks, so nothing private from that sheet can
end up in a run file, the state or an email. `match` finds the sheet row for a candidate or tracker
entry; a row whose Status is "Done" means the team applied for that opening.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

from .common import norm, url_norm

APPLIED_STATUSES = {"done", "applied", "submitted"}
APPLIED = "APPLIED"
ON_SHEET = "ON-SHEET"        # D22: on the team sheet with any other status
HEADERS = {"name": ("name", "event", "programme", "program"), "url": ("url", "link"),
           "status": ("status",), "deadline": ("deadline",), "assigned": ("assigned", "owner")}
STOP = {"the", "and", "for", "of", "a", "an", "in", "by", "with", "to", "via", "x", "programme", "program",
        "programmes", "programs", "challenge", "challenges", "accelerator", "acceleration", "award", "awards",
        "competition", "innovation", "innovative", "open", "call", "startup", "startups", "2025", "2026", "2027",
        "2028", "ai", "future", "technology", "technologies", "tech", "construction", "smart", "digital",
        "international", "national", "global", "group", "hub", "lab", "labs", "centre", "center", "foundation",
        "portal", "leading", "edge", "only", "application", "applications", "apply", "route", "track", "cohort",
        "edition", "rolling", "new", "next", "gen"}
AGGREGATOR_HOSTS = ("leadingedgeonly.com", "typeform.com", "tally.so", "eiicon.net", "brightidea.com",
                    "awardsplatform.com", "docs.google.com", "forinov.fr", "hs-sites-eu1.com", "lineup.ninja")


def _url(url: str) -> str:
    """Comparison key: normalised URL without a trailing index page or .html/-html suffix."""
    try:
        u = url_norm(url)
    except ValueError:
        return ""
    u = re.sub(r"/index(\.html?)?$", "", u)
    return re.sub(r"([-.])html?$", "", u) or u


MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                       "nov", "dec"), start=1)}


def parse_deadline(text: str) -> dt.date | None:
    """A calendar date from the sheet's free-text deadline, or None (rolling, blank, month-only, no year)."""
    t = (text or "").strip().casefold()
    if not t:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3,})\.?\s+(\d{4})", t)      # 29th Jan 2027
        if m and m.group(2)[:3] in MONTHS:
            d, mo, y = int(m.group(1)), MONTHS[m.group(2)[:3]], int(m.group(3))
        else:
            m = re.search(r"([a-z]{3,})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", t)   # January 8, 2027
            if m and m.group(1)[:3] in MONTHS:
                mo, d, y = MONTHS[m.group(1)[:3]], int(m.group(2)), int(m.group(3))
            else:
                m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)                      # 31/12/2026
                if not m:
                    return None
                d, mo, y = map(int, m.groups())
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def _host(u: str) -> str:
    return u.split("/")[2] if u.count("/") >= 2 else ""


def _tokens(name: str) -> set[str]:
    return {t for t in norm(name).split() if t not in STOP and len(t) > 1}


def extract(values: list[list], extracted_on: str, source: str = "") -> dict:
    """Turn a Sheets `values` grid into the sanitised applied-sheet context."""
    if not values:
        raise ValueError("The applied sheet is empty.")
    head = [norm(h) for h in values[0]]
    cols: dict[str, int] = {}
    for field, names in HEADERS.items():
        for i, h in enumerate(head):
            if any(h == n or h.startswith(n + " ") or h.endswith(" " + n) for n in names) and field not in cols:
                cols[field] = i
    for required in ("name", "url", "status"):
        if required not in cols:
            raise ValueError(f"The applied sheet has no '{required}' column (header row: {values[0]}).")

    def cell(row, field):
        i = cols.get(field)
        return str(row[i]).strip() if i is not None and i < len(row) and row[i] is not None else ""

    rows = []
    for n, row in enumerate(values[1:], start=2):
        name, url = cell(row, "name"), cell(row, "url")
        if not name and not url:
            continue
        if re.search(r"(password|passwd|pwd)\s*[:=]", name, re.I):     # never carry a credential
            name = ""
        status = cell(row, "status")
        rows.append({"row": n, "name": name, "url": url, "url_key": _url(url), "status": status,
                     "applied": status.casefold() in APPLIED_STATUSES, "deadline": cell(row, "deadline"),
                     "assigned": cell(row, "assigned")})
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {"source": source, "extracted_on": extracted_on, "sha256": digest, "rows": rows,
            "applied_count": sum(r["applied"] for r in rows),
            "note": "Sanitised: only name, URL, status, deadline and assignee are kept. Status 'Done' = applied."}


EDITION_WORDS = re.compile(r"\b(19|20)\d{2}\b|\b\d+(st|nd|rd|th)\b|\b(edition|cohort|round|season|batch|intake)\s*\d*\b")


def _core(name: str) -> str:
    """The name without years and edition or cohort numbers, so 'X Awards 2027' equals 'X Awards'."""
    return " ".join(EDITION_WORDS.sub(" ", norm(name)).split())


def _path(u: str) -> str:
    return "/" + "/".join(u.split("/")[3:]) if u.count("/") >= 3 else "/"


def _is_prefix(a: str, b: str) -> bool:
    """Path a is a proper, non-root prefix of path b (on segment boundaries)."""
    return a != "/" and (b == a or b.startswith(a.rstrip("/") + "/"))


def _score(c: dict, r: dict, hosts_in_sheet: dict) -> int:
    cu, ru = _url(c.get("url", "")), r["url_key"]
    cname, rname = _core(c.get("name", "")), _core(r["name"])
    ctok, rtok = _tokens(c.get("name", "")), _tokens(r["name"])
    if cu and ru and cu == ru:
        # A site's home page can host many calls (BIG 2.0 lists one problem statement per corporate):
        # the same root URL counts only when the names share a distinctive word.
        return 100 if _path(ru) != "/" or (ctok & rtok) else 0
    same_host = bool(cu and ru) and _host(cu) == _host(ru)
    if same_host:
        cp, rp = _path(cu), _path(ru)
        if _is_prefix(rp, cp):                  # candidate is the sheet row's page or a sub-page
            return 90
        if _is_prefix(cp, rp):                  # candidate is a listing page above the sheet row's call:
            small = min(len(ctok), len(rtok)) or 1   # only the same programme if the names agree
            return 90 if len(ctok & rtok) / small >= 0.6 else 0
        if cp != "/" and rp != "/":            # same site, different pages: different programmes
            return 85 if rname and rname == cname else 0
    if rname and rname == cname:
        return 85
    if not rtok or not ctok:
        return 0
    small = min(len(rtok), len(ctok))
    overlap = len(rtok & ctok) / small
    aggregator = any(_host(ru) == h or _host(ru).endswith("." + h) for h in AGGREGATOR_HOSTS)
    if same_host and not aggregator and hosts_in_sheet.get(_host(ru), 0) == 1 and overlap >= 0.6:
        return 70                               # one site, one sheet row, names agree
    if small >= 3 and (rtok <= ctok or ctok <= rtok):
        return 60                               # a distinctive name contained in the other
    return 0


def match(c: dict, ctx: dict | None) -> dict | None:
    """The sheet row that is the same programme as `c`, or None: the same URL, the same page or a
    parent page on the same site, the same name, or a distinctive name contained in the other."""
    if not ctx:
        return None
    hosts: dict[str, int] = {}
    for r in ctx["rows"]:
        if r["url_key"]:
            hosts[_host(r["url_key"])] = hosts.get(_host(r["url_key"]), 0) + 1
    pinned = c.get("team_sheet_row")
    if pinned:                                  # the verifier judged it the same programme (D15)
        for r in ctx["rows"]:
            if r["row"] == pinned:
                return r
    best, best_score = None, 0
    for r in ctx["rows"]:
        sc = _score(c, r, hosts)
        if sc > best_score or (sc == best_score and sc and r["applied"] and not best["applied"]):
            best, best_score = r, sc
    return best if best_score else None


def applied_match(c: dict, ctx: dict | None, run_day: dt.date | None = None) -> dict | None:
    """The sheet row for the same programme whose status says viAct applied for it.

    The one exception is an evidenced later opening: `c` carries new_cycle_evidence AND the opening
    the team applied for has a dated deadline that has passed by `run_day`. A rolling or undated row
    is always treated as the same opening, so the team is never nudged to apply twice.
    """
    r = match(c, ctx)
    if not r or not r["applied"]:
        return None
    closed = parse_deadline(r["deadline"])
    if (c.get("new_cycle_evidence") or "").strip() and run_day and closed and closed < run_day:
        return None
    return r


# --- Annual windows (D20): remember when each team-sheet programme closed, so next year's edition is
# checked in time instead of only being reported "not open".
WATCH_LEAD_DAYS = 120          # start looking this long before the expected next deadline


def remember_windows(windows: dict, ctx: dict | None, run_id: str) -> dict:
    """Update `windows` (state learning) with every sheet row that has a calendar deadline."""
    for r in (ctx or {}).get("rows", []):
        d = parse_deadline(r.get("deadline", ""))
        if not d or not r.get("name"):
            continue
        key = _core(r["name"]) or norm(r["name"])
        old = windows.get(key)
        if old and old.get("last_deadline", "") >= d.isoformat():
            continue
        windows[key] = {"name": r["name"], "url": r.get("url", ""), "status": r.get("status", ""),
                        "last_deadline": d.isoformat(), "seen_run": run_id}
    return windows


def annual_watch(windows: dict, ctx: dict | None, today: dt.date) -> list[dict]:
    """Programmes whose next edition is expected within WATCH_LEAD_DAYS (or overdue for a check)."""
    merged = dict(windows or {})
    remember_windows(merged, ctx, today.isoformat())
    out = []
    for w in merged.values():
        if w.get("status", "").casefold() == "paid":
            continue
        last = dt.date.fromisoformat(w["last_deadline"])
        nxt = last
        while nxt < today:
            nxt = nxt.replace(year=nxt.year + 1) if not (nxt.month == 2 and nxt.day == 29) else nxt.replace(year=nxt.year + 1, day=28)
        if last >= today:
            continue                                   # the current opening is still running
        if (nxt - today).days <= WATCH_LEAD_DAYS:
            out.append({**w, "expected_next_deadline": nxt.isoformat(),
                        "note": f"Closed {last.isoformat()}; next edition expected around {nxt.isoformat()}."})
    return sorted(out, key=lambda w: w["expected_next_deadline"])


def slices(ctx: dict | None, parts: int = 4) -> list[list[dict]]:
    """Split the sheet rows (except Paid) into `parts` contiguous slices for the C6-d scouts."""
    rows = [r for r in (ctx or {}).get("rows", []) if r.get("status", "").casefold() != "paid" and r.get("name")]
    size = -(-len(rows) // parts) if rows else 0
    return [rows[i * size:(i + 1) * size] for i in range(parts)]
