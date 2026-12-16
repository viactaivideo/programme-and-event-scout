"""Persistent scout state: dedup across runs, new editions, history and run status.

The state is a single JSON document stored (gzipped) in the Drive `state/` folder. Each production
run uploads a NEW version and never edits an old one, so the folder is an append-only history.
"""
from __future__ import annotations

import copy
import datetime as dt

from .common import ROLLING, UNCONFIRMED, is_iso_date, norm, now_utc, url_norm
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


def same_programme(a: dict, b: dict) -> bool:
    if norm(a["programme_key"]) == norm(b["programme_key"]):
        return True
    ua, ub = _safe_url(a["url"]), _safe_url(b["url"])
    if ua and ua == ub:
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
    for c in sorted(candidates, key=rank_key):
        twin = next((k for k in kept if same_programme(k, c) and not is_new_cycle(k, c)
                     and not is_new_cycle(c, k)), None)
        if twin:
            _merge_sighting(twin, c)
        else:
            kept.append(c)
    return kept


def merge_run(run: dict, state: dict) -> dict:
    """Classify a validated run and merge it into `state` (mutated). Returns the run record."""
    check_state(state)
    run_id = run["run_id"]
    stamp = now_utc().isoformat()
    classified = _dedupe_within_run([classify(c) for c in run["candidates"]])
    new_keys, updated_keys, tracked = [], [], []

    for c in classified:
        if c["tier"] == 3:
            continue
        match = next(((k, e) for k, e in state["entries"].items()
                      if same_programme(e, c) and not is_new_cycle(e, c)), None)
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
                   "updated": len(updated_keys)},
        "coverage": {s: sum(1 for r in run["coverage"] if r["status"] == s)
                     for s in ("checked", "partial", "inaccessible", "not-worked")},
        "new_keys": new_keys, "updated_keys": updated_keys,
    }
    state["runs"][run_id] = record
    return {"record": record, "classified": classified, "run": run}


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
