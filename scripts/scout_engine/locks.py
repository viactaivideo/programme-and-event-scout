"""Production run lock using small files in the Drive `locks/` folder.

Protocol (the agent performs the Drive calls, this module makes the decisions):
  1. List locks/ -> `before` decision. Any LIVE lock (younger than the TTL) -> stop.
  2. Create `lock-<run_id>-<nonce>.json`.
  3. List locks/ again -> `after` decision. Proceed only if our lock is the oldest live lock;
     otherwise trash ours and stop. This closes the race between two runs that both passed step 1.
  4. Trash our lock when the run ends (success or failure). Stale locks older than the TTL are
     ignored (and may be trashed) so a crashed run cannot block the schedule forever.
"""
from __future__ import annotations

import datetime as dt
import secrets

from .common import CONFIG

TTL = dt.timedelta(hours=CONFIG.get("lock_ttl_hours", 3))


def lock_title(run_id: str, nonce: str | None = None) -> str:
    return f"lock-{run_id}-{nonce or secrets.token_hex(4)}.json"


def _parse(listing: list[dict]) -> list[dict]:
    out = []
    for f in listing:
        title = f.get("title", "")
        if not title.startswith("lock-") or f.get("trashed"):
            continue
        created = dt.datetime.fromisoformat(f["createdTime"].replace("Z", "+00:00"))
        out.append({"id": f.get("id", ""), "title": title, "created": created})
    return sorted(out, key=lambda x: (x["created"], x["title"]))


def decide(listing: list[dict], now: dt.datetime, own_title: str | None = None) -> dict:
    locks = _parse(listing)
    live = [l for l in locks if now - l["created"] < TTL]
    stale = [l["id"] for l in locks if now - l["created"] >= TTL]
    if own_title is None:
        if live:
            return {"decision": "STOP", "reason": f"Another production run holds {live[0]['title']}.",
                    "stale_ids": stale}
        return {"decision": "CREATE", "reason": "No live lock.", "stale_ids": stale}
    if not any(l["title"] == own_title for l in live):
        return {"decision": "STOP", "reason": f"Own lock {own_title} not visible yet; retry the listing.",
                "stale_ids": stale}
    if live[0]["title"] == own_title:
        return {"decision": "PROCEED", "reason": "Own lock is the oldest live lock.", "stale_ids": stale}
    return {"decision": "STOP", "reason": f"Lost the race to {live[0]['title']}; trash own lock and stop.",
            "stale_ids": stale}
