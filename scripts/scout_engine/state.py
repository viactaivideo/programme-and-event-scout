"""Persistent scout state: dedup across runs, new editions, history and run status.

The state is a single JSON document stored (gzipped) in the Drive `state/` folder. Each production
run uploads a NEW version and never edits an old one, so the folder is an append-only history.
"""
from __future__ import annotations

import copy
import datetime as dt

from .applied import APPLIED, ON_SHEET, applied_match, match as sheet_match, remember_windows
from .common import ROLLING, TENDER, UNCONFIRMED, is_iso_date, norm, now_utc, tender_match, url_norm
from .model import classify, rank_key

SCHEMA_VERSION = 2
NON_EDITIONS = {"", "unspecified", "unknown", "rolling", "n a", "na"}


class StateError(RuntimeError):
    pass


def new_state() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": now_utc().isoformat(),
        "next_seq": 1,
        "entries": {},      # published Tier 1/2 opportunities = tracker rows
        "rejections": {},   # latest Tier 3 decision per programme/edition
        "upcoming": {},     # programmes expected to open (calendar)
        "learning": {"master_rules": {}, "suggested_owners": [], "blocked_sources": {}, "signals": []},
        "runs": {},
    }


def check_state(state: dict) -> dict:
    if state.get("schema_version") != SCHEMA_VERSION:
        raise StateError(f"Unsupported state schema_version {state.get('schema_version')!r}.")
    for key in ("entries", "rejections", "upcoming", "learning", "runs", "next_seq"):
        if key not in state:
            raise StateError(f"State is missing '{key}'.")
    return state


def entry_key(c: dict) -> str:
    return f"{norm(c['programme_key'])}|{norm(c['edition'])}"


def _safe_url(url: str) -> str | None:
    try:
        return url_norm(url)
    except ValueError:
        return None


GENERIC_URL_HOSTS = ("docs.google.com", "drive.google.com", "linkedin.com", "mail.google.com")


def _identity_url(url: str, shared: frozenset = frozenset()) -> str | None:
    """A URL that can identify a programme: not a shared, aggregator or document link."""
    u = _safe_url(url)
    if not u or u in shared:
        return None
    host = u.split("/")[2] if u.count("/") >= 2 else ""
    if any(host == h or host.endswith("." + h) for h in GENERIC_URL_HOSTS):
        return None
    return u


def shared_urls(candidates: list[dict]) -> frozenset:
    """URLs that several different programmes in one run point at (a list page, an article, a sheet)."""
    keys_by_url: dict[str, set] = {}
    for c in candidates:
        u = _safe_url(c["url"])
        if u:
            keys_by_url.setdefault(u, set()).add(norm(c["programme_key"]))
    return frozenset(u for u, keys in keys_by_url.items() if len(keys) > 1)


def same_programme(a: dict, b: dict, shared: frozenset = frozenset()) -> bool:
    """Same programme: same key; or same identifying URL from the same owner; or same name and owner."""
    if norm(a["programme_key"]) == norm(b["programme_key"]):
        return True
    ua, ub = _identity_url(a["url"], shared), _identity_url(b["url"], shared)
    if ua and ua == ub and norm(a["owner"]) == norm(b["owner"]):
        return True
    return norm(a["name"]) == norm(b["name"]) and norm(a["owner"]) == norm(b["owner"])


def is_new_cycle(existing: dict, cand: dict) -> bool:
    """A different, evidenced and currently open edition of a known programme is a NEW opportunity."""
    return (norm(cand["edition"]) not in NON_EDITIONS
            and norm(cand["edition"]) != norm(existing["edition"])
            and bool(cand.get("new_cycle_evidence", "").strip()))


def _merge_sighting(kept: dict, other: dict) -> None:
    kept["channels"] = sorted(set(kept["channels"]) | set(other["channels"]))
    seen = {(e["url"], e["finding"]) for e in kept["evidence"]}
    kept["evidence"] += [e for e in other["evidence"] if (e["url"], e["finding"]) not in seen]
    kept["sightings"] = kept.get("sightings", 1) + 1


def _dedupe_within_run(candidates: list[dict]) -> list[dict]:
    kept: list[dict] = []
    shared = shared_urls(candidates)
    for c in sorted(candidates, key=rank_key):
        twin = next((k for k in kept if same_programme(k, c, shared) and not is_new_cycle(k, c)
                     and not is_new_cycle(c, k)), None)
        if twin:
            _merge_sighting(twin, c)
        else:
            kept.append(c)
    return kept


def merge_run(run: dict, state: dict, applied: dict | None = None) -> dict:
    """Classify a validated run and merge it into `state` (mutated). Returns the run record.

    `applied` is the sanitised team task sheet (applied.extract): a candidate the team already
    applied for (D15) is Tier 3 APPLIED, any other sheet row Tier 3 ON-SHEET (D22); neither reaches
    the tracker.
    """
    check_state(state)
    run_id = run["run_id"]
    stamp = now_utc().isoformat()
    classified = _dedupe_within_run([classify(c) for c in run["candidates"]])
    shared = shared_urls(run["candidates"])
    _remember_sheet_rows(classified, state, shared)
    _apply_team_sheet(classified, applied, run_day(run_id))
    new_keys, updated_keys, tracked = [], [], []
    retracted_keys = _retract(state, run_id, applied)
    if applied:
        state["learning"]["applied_sheet"] = {k: applied.get(k) for k in ("source", "extracted_on", "sha256", "applied_count")}
        state["learning"]["applied_sheet"]["rows"] = len(applied["rows"])
        remember_windows(state["learning"].setdefault("annual_windows", {}), applied, run_id)

    for c in classified:
        if c["tier"] == 3:
            continue
        match = next(((k, e) for k, e in state["entries"].items()
                      if same_programme(e, c, shared) and not is_new_cycle(e, c)), None)
        if match:
            key, entry = match
            changed = (c["deadline"] != entry["deadline"]
                       and (is_iso_date(c["deadline"]) or c["deadline"] == ROLLING))
            if changed or (entry["tier"] == 2 and c["tier"] == 1):
                for field in ("deadline", "deadline_note", "caveats", "relevance", "tier", "score",
                              "score_components", "filters", "evidence"):
                    entry[field] = copy.deepcopy(c[field])
                entry["updated_run"] = run_id
                updated_keys.append(key)
            entry["last_seen_run"] = run_id
            c["tier"], c["reason_code"] = 3, "DUPLICATE"
            c["reason"] = f"Already in the tracker since {entry['first_run']}."
            c["tracked_key"] = key
            tracked.append(key)
            continue
        key = entry_key(c)
        while key in state["entries"]:          # same key but a different programme family
            key += "+"
        entry = copy.deepcopy(c)
        entry.update(seq=state["next_seq"], first_run=run_id, last_seen_run=run_id,
                     added_at=stamp, delivered=False)
        state["next_seq"] += 1
        state["entries"][key] = entry
        new_keys.append(key)

    for c in classified:
        if c["tier"] != 3 or c["reason_code"] == "DUPLICATE":
            continue
        key = entry_key(c)
        previous = state["rejections"].get(key, {})
        state["rejections"][key] = {**copy.deepcopy(c), "first_run": previous.get("first_run", run_id),
                                    "last_run": run_id}
        if c["reason_code"].startswith("NOT-OPEN") and c.get("expected_opening", "").strip():
            _upcoming(state, c["name"], c["owner"], c["expected_opening"], c["url"],
                      f"Closed now ({c['reason']})", run_id)

    for item in run["opening_soon"]:
        _upcoming(state, item["name"], item["owner"], item["expected_opening"], item["url"],
                  item["basis"], run_id)

    learning = state["learning"]
    for owner in run["suggested_owners"]:
        learning["suggested_owners"].append({**owner, "run_id": run_id})
    for sig in run["signals"]:
        learning["signals"].append({**sig, "run_id": run_id})
    for row in run["coverage"]:
        if row["status"] in ("inaccessible", "not-worked"):
            src = learning["blocked_sources"].setdefault(row["source"], {"count": 0})
            src.update(count=src["count"] + 1, last_run=run_id, last_note=row["note"])

    tiers = [c["tier"] for c in classified]
    record = {
        "run_id": run_id, "mode": run["mode"], "status": "merged", "merged_at": stamp,
        "master": run["master"],
        "counts": {"candidates": len(run["candidates"]), "distinct": len(classified),
                   "tier1": sum(1 for k in new_keys if state["entries"][k]["tier"] == 1),
                   "tier2": sum(1 for k in new_keys if state["entries"][k]["tier"] == 2),
                   "tier3": tiers.count(3) - len(tracked), "already_tracked": len(tracked),
                   "updated": len(updated_keys), "retracted": len(retracted_keys),
                   "applied": sum(1 for c in classified if c["reason_code"] == APPLIED),
                   "on_sheet": sum(1 for c in classified if c["reason_code"] == ON_SHEET)},
        "coverage": {s: sum(1 for r in run["coverage"] if r["status"] == s)
                     for s in ("checked", "partial", "inaccessible", "not-worked")},
        "new_keys": new_keys, "updated_keys": updated_keys, "retracted_keys": retracted_keys,
    }
    state["runs"][run_id] = record
    # Full coverage detail of the latest run only (older runs keep their counts in `runs`).
    state["coverage_latest"] = {"run_id": run_id, "rows": copy.deepcopy(run["coverage"]),
                                "limitations": list(dict.fromkeys(run["limitations"]))}
    return {"record": record, "classified": classified, "run": run}


def _team_sheet_note(row: dict) -> str:
    who = f", assigned {row['assigned']}" if row.get("assigned") else ""
    return f"Team task sheet row {row['row']}: status '{row['status'] or 'blank'}'{who}."


def _apply_team_sheet(classified: list[dict], applied: dict | None, day: dt.date) -> None:
    """D15 + D22: every programme on the team task sheet is Tier 3 and never reaches the tracker.

    `APPLIED` when the row says the team applied (Status Done); `ON-SHEET` for any other status
    (blank, End, Paid, ...): the team already tracks it there. A later edition of an applied row
    (D15 exception) is still kept out of the tracker (D22) but flagged `new_edition` for the digest.
    """
    if not applied:
        return
    for c in classified:
        row = sheet_match(c, applied)
        if not row:
            continue
        c["team_sheet"] = {k: row[k] for k in ("row", "name", "status", "applied", "assigned")}
        c["team_sheet_row"] = row["row"]        # sticky: a renamed later sighting still matches (D22)
        if applied_match(c, applied, day):
            c["tier"], c["reason_code"] = 3, APPLIED
            c["reason"] = (f"Already applied for by the team (D15). {_team_sheet_note(row)} "
                           f"Only an evidenced later opening after a dated, passed deadline is reported again.")
        else:
            later = bool(row["applied"])        # applied row, but an evidenced later edition
            c["tier"], c["reason_code"] = 3, ON_SHEET
            c["new_edition"] = later
            c["reason"] = ((f"New edition of a programme the team applied for; kept off the tracker because "
                            f"it is on the team task sheet (D22). {_team_sheet_note(row)}") if later else
                           f"Already on the team task sheet, so not repeated in the tracker (D22). {_team_sheet_note(row)}")


def _remember_sheet_rows(classified: list[dict], state: dict, shared) -> None:
    """D22: a programme once matched to a team task sheet row keeps that row, so the sheet match holds
    when a later run finds it under another name or URL that the matcher alone would miss."""
    known = [r for r in state["rejections"].values()
             if r.get("reason_code") in (APPLIED, ON_SHEET) and r.get("team_sheet_row")]
    for c in classified:
        if c.get("team_sheet_row"):
            continue
        hit = next((r for r in known if same_programme(r, c, shared)), None)
        if hit:
            c["team_sheet_row"] = hit["team_sheet_row"]


def _retract(state: dict, run_id: str, applied: dict | None) -> list[str]:
    """Move tracker rows that the current rules exclude to rejections: tenders (D14) and every
    programme on the team task sheet, applied (D15) or not (D22).

    Runs on every merge, so a rule or sheet row added after an entry was published removes it from
    the tracker at the next run; the full Sheet rewrite then drops the row and the digest reports it.
    """
    retracted = []
    for key in list(state["entries"]):
        entry = state["entries"][key]
        hit = tender_match(entry)
        if hit:
            code, why = TENDER, f"tender/procurement, not a programme (D14; matched '{hit}')"
        else:
            row = sheet_match(entry, applied)
            if not row:
                continue
            if row["applied"]:
                code, why = APPLIED, f"the team already applied for it (D15). {_team_sheet_note(row)}"
            else:
                code, why = ON_SHEET, f"it is on the team task sheet (D22). {_team_sheet_note(row)}"
        rejected = state["entries"].pop(key)
        if not hit:
            rejected["team_sheet_row"] = row["row"]
        rejected.update(tier=3, reason_code=code, retracted_run=run_id, last_run=run_id,
                        reason=f"Removed from the tracker: {why}")
        for field in ("delivered", "delivered_run", "last_seen_run", "updated_run"):
            rejected.pop(field, None)
        state["rejections"][key] = rejected
        retracted.append(key)
    return retracted


def _upcoming(state, name, owner, expected, url, basis, run_id):
    key = norm(owner) + "|" + norm(name)
    prev = state["upcoming"].get(key, {})
    state["upcoming"][key] = {"name": name, "owner": owner, "expected_opening": expected, "url": url,
                              "basis": basis, "first_seen": prev.get("first_seen", run_id),
                              "last_seen": run_id}


def undelivered_keys(state: dict, exclude: list[str]) -> list[str]:
    """Entries whose digest was never confirmed sent (carried into this digest), except `exclude`."""
    skip = set(exclude)
    return [k for k, e in state["entries"].items() if not e.get("delivered") and k not in skip]


def pending_runs(state: dict) -> list[str]:
    return [rid for rid, r in state["runs"].items() if r.get("status") == "sending"]


def set_run_status(state: dict, run_id: str, status: str, **extra) -> None:
    if run_id not in state["runs"]:
        raise StateError(f"Run {run_id} is not in the state.")
    run = state["runs"][run_id]
    run.update(status=status, **extra)
    run.setdefault("history", []).append({"status": status, "at": now_utc().isoformat()})
    if status == "sent":
        for key in run.get("digest_keys", []):
            if key in state["entries"]:
                state["entries"][key]["delivered"] = True
                state["entries"][key]["delivered_run"] = run_id


def tracker_entries(state: dict) -> list[dict]:
    return sorted(state["entries"].values(), key=lambda e: e["seq"])


def run_day(run_id: str) -> dt.date:
    return dt.date.fromisoformat(run_id)


__all__ = ["new_state", "check_state", "merge_run", "set_run_status", "tracker_entries",
           "undelivered_keys", "pending_runs", "StateError", "UNCONFIRMED"]
