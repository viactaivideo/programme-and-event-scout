#!/usr/bin/env python3
"""viAct Opportunity Scout command line.

Offline and deterministic: this script never calls Google, Gmail or any website. In Production
Scout Mode the agent performs the connector calls (Drive download/upload, Gmail send) and uses
these commands for every decision and every file it uploads. See .claude/skills/viact-opportunity-scout.

Commands
  master-extract XLSX --out FILE           read-only rules/calendar/signals from a master export
  split-batches --run-dir D [--size 75]                          channels/*.json -> batches/batch-N.json
  merge-verified --run-dir D                                      verified-*.json -> verified.json
  assemble --run-dir D --run-id R --mode M [--master-context F]   channels/*.json + verified.json -> run.json
  history-summary [--state F] --out FILE   what is already tracked (for scouts and the verifier)
  status --state F                         run statuses; runs needing Gmail reconciliation
  validate RUN                             check a run JSON against config/run.schema.json
  preview RUN --out DIR [--state F] [--master-context F]      Research Mode outputs (no uploads)
  latest-state --listing F                 choose the newest state file from a Drive listing
  lock-decide --listing F [--own-title T]  lock protocol decision (see scout_engine/locks.py)
  lock-title RUN_ID                        a fresh lock file title
  reconcile --state F --run-id R (--sent-message-id ID | --not-sent) --out DIR
  prepare RUN --out DIR (--state F | --fresh) [--master-context F]   production stage 1 (gated)
  finalize --out DIR --records-link URL [--tracker-link URL]         fill links into the email (tracker link defaults to the Google Sheet)
  mark-sent --out DIR --message-id ID      production stage 3: state version recording delivery
  mark-failed --out DIR --error TEXT       production stage 3 on delivery failure
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scout_engine import applied as ap, digest, locks, master, state as st  # noqa: E402
from scout_engine.common import (CONFIG, RECORDS_TITLE, TRACKER_TITLE, XLSX_MIME, file_ref,  # noqa: E402
                                 now_utc, read_json, today_ist, url_norm, write_json)
from scout_engine.model import RunInvalid, validate_run  # noqa: E402
from scout_engine.workbook import records_bytes, tracker_bytes, tracker_values  # noqa: E402

FOLDER_LINK = f"https://drive.google.com/drive/folders/{CONFIG['scout_folder_id']}"


class Refused(RuntimeError):
    """A safety rule stopped the command. The message says why and what to do."""


def _listing(path) -> list[dict]:
    data = read_json(path)
    return data.get("files", []) if isinstance(data, dict) else data


def _load_state(path: str | None) -> dict:
    return st.check_state(read_json(path)) if path else st.new_state()


def _apply_master(state: dict, ctx_path: str | None) -> dict | None:
    if not ctx_path:
        return None
    ctx = read_json(ctx_path)
    state["learning"]["master_rules"] = {
        "source_sha256": ctx["source_sha256"], "extracted_on": ctx["extracted_on"],
        "summary": ctx["rule_summary"],
        "rules": [{k: r.get(k, "") for k in ("name", "category", "remark", "url")} for r in ctx["rules"]],
    }
    return ctx


def _load_applied(path: str | None) -> dict | None:
    if not path:
        return None
    ctx = read_json(path)
    if "rows" not in ctx or "sha256" not in ctx:
        raise Refused(f"{path} is not an applied-sheet context (run `applied-extract` on the Sheets values first).")
    return ctx


def cmd_applied_extract(a):
    """Sanitise the team task sheet (D15) from a saved Google Sheets get_values result."""
    data = read_json(a.values)
    values = data["values"] if isinstance(data, dict) else data
    ctx = ap.extract(values, today_ist().isoformat(), source=CONFIG.get("applied_sheet_id", ""))
    write_json(a.out, ctx)
    print(json.dumps({"rows": len(ctx["rows"]), "applied": ctx["applied_count"], "sha256": ctx["sha256"],
                      "out": a.out}, indent=2))


def _write_outputs(out: Path, merged: dict, state: dict, digest_keys, carried, preview: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    tracker = out / TRACKER_TITLE
    records = out / RECORDS_TITLE
    run_id = merged["record"].get("run_id")
    entries = st.tracker_entries(state)
    tracker.write_bytes(tracker_bytes(entries, run_id))
    records.write_bytes(records_bytes(state))
    values = tracker_values(entries, run_id)
    write_json(out / "tracker_values.json", {
        "spreadsheetId": CONFIG.get("tracker_sheet_id", ""),
        "range": f"{CONFIG.get('tracker_sheet_tab', 'Opportunities')}!A1:D{len(values)}",
        "clear_range": f"{CONFIG.get('tracker_sheet_tab', 'Opportunities')}!A{len(values) + 1}:D{len(values) + 200}",
        "rows": len(values) - 1, "values": values})
    subject, text, html = digest.render(merged, state, digest_keys, carried, preview)
    (out / "email.template.txt").write_text(text, encoding="utf-8")
    (out / "email.template.html").write_text(html, encoding="utf-8")
    write_json(out / "classified.json", {"record": merged["record"], "classified": merged["classified"]})
    return {"subject": subject, "tracker": str(tracker), "records": str(records)}


def cmd_master_extract(a):
    ctx = master.extract(a.xlsx, today_ist())
    write_json(a.out, ctx)
    print(json.dumps({"rules": len(ctx["rules"]), "rule_summary": ctx["rule_summary"],
                      "calendar": len(ctx["calendar"]), "signals": len(ctx["signals"]),
                      "source_sha256": ctx["source_sha256"], "out": a.out}, indent=2))


def _cluster_key_name(name: str) -> str:
    return re.sub(r"(20\d\d|[^a-z0-9])", "", name.casefold())[:40]


def cmd_split_batches(a):
    """Split channels/*.json candidates into verifier batches, keeping likely sightings of one programme together."""
    d = Path(a.run_dir)
    rows = []
    for f in sorted((d / "channels").glob("*.json")):
        for c in read_json(f).get("candidates", []):
            rows.append(dict(c, _source_file=f.stem))
    if not rows:
        raise Refused(f"No candidates in {d / 'channels'}.")
    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen: dict[str, int] = {}
    for i, c in enumerate(rows):
        try:
            u = url_norm(c.get("url", ""))
        except ValueError:
            u = ""
        for key in ("k:" + str(c.get("programme_key", "")).casefold(), "u:" + u, "n:" + _cluster_key_name(c.get("name", ""))):
            if key in ("k:", "u:", "n:"):
                continue
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    groups: dict[int, list[int]] = {}
    for i in range(len(rows)):
        groups.setdefault(find(i), []).append(i)
    n = max(1, -(-len(rows) // a.size))
    batches: list[list[int]] = [[] for _ in range(n)]
    for g in sorted(groups.values(), key=len, reverse=True):
        min(batches, key=len).extend(g)
    out = d / "batches"
    out.mkdir(exist_ok=True)
    for k, b in enumerate(batches, 1):
        write_json(out / f"batch-{k}.json", {"candidates": [rows[i] for i in b]})
    print(json.dumps({"rows": len(rows), "clusters": len(groups), "batches": [len(b) for b in batches],
                      "dir": str(out)}, indent=2))


def cmd_merge_verified(a):
    """Merge verified-*.json batch files into verified.json (the engine de-duplicates sightings later)."""
    d = Path(a.run_dir)
    files = sorted(d.glob("verified-*.json"))
    if not files:
        raise Refused(f"No verified-*.json batch files in {d}.")
    cands, lims = [], []
    for f in files:
        part = read_json(f)
        cands += [{k: v for k, v in c.items() if not k.startswith("_")} for c in part["candidates"]]
        lims += part.get("limitations", [])
    write_json(d / "verified.json", {"candidates": cands, "limitations": list(dict.fromkeys(lims))})
    print(f"Merged {len(files)} batch files: {len(cands)} candidates -> {d / 'verified.json'}")


def cmd_assemble(a):
    """Combine channels/*.json (coverage, calendar, signals...) and verified.json into run.json."""
    d = Path(a.run_dir)
    channel_files = sorted((d / "channels").glob("*.json"))
    if not channel_files:
        raise Refused(f"No channel outputs in {d / 'channels'}.")
    run = {"run_id": a.run_id, "mode": a.mode, "candidates": [], "coverage": [], "opening_soon": [],
           "signals": [], "portals": [], "suggested_owners": [], "limitations": []}
    for f in channel_files:
        part = read_json(f)
        for key in ("coverage", "opening_soon", "signals", "portals", "suggested_owners", "limitations"):
            run[key] += part.get(key, [])
    verified = read_json(d / "verified.json")
    run["candidates"] = verified["candidates"]
    run["limitations"] += verified.get("limitations", [])
    run["suggested_owners"] = run["suggested_owners"][:10]
    if a.master_context:
        ctx = read_json(a.master_context)
        run["master"] = {"available": True, "sha256": ctx["source_sha256"],
                         "note": f"{len(ctx['rules'])} reviewer rules, {len(ctx['calendar'])} calendar items, "
                                 f"{len(ctx['signals'])} signals (read-only; not used for dedup)"}
    else:
        run["master"] = {"available": False, "sha256": "", "note": "Master sheet not read in this session."}
        run["limitations"].append("Master sheet unavailable: learned rules, calendar and signals not applied.")
    seen = set()
    for key in ("opening_soon", "signals", "portals"):
        uniq = []
        for item in run[key]:
            ident = (key, json.dumps(item, sort_keys=True).casefold())
            if ident not in seen:
                seen.add(ident)
                uniq.append(item)
        run[key] = uniq
    path = write_json(d / "run.json", run)
    validate_run(run)
    print(f"Assembled {path}: {len(channel_files)} channel files, {len(run['candidates'])} verified candidates, "
          f"{len(run['coverage'])} coverage rows.")


def cmd_history_summary(a):
    """Compact view of the tracker state for scouts and the verifier (what is already tracked)."""
    state = _load_state(a.state)
    summary = {
        "tracked": [{k: e.get(k) for k in ("programme_key", "edition", "name", "owner", "url", "deadline",
                                            "first_run")} for e in st.tracker_entries(state)],
        "upcoming": list(state["upcoming"].values()),
        "recent_rejections": [{k: r.get(k) for k in ("programme_key", "edition", "name", "reason_code",
                                                      "reason", "last_run")}
                              for r in state["rejections"].values()],
        "blocked_sources": state["learning"]["blocked_sources"],
        "applied": [{k: r.get(k) for k in ("row", "name", "url", "status", "applied", "deadline", "assigned")}
                    for r in (_load_applied(a.applied) or {"rows": []})["rows"]],
        "applied_note": "D15: rows with applied=true were applied for by the team. Report them only as an "
                        "evidenced later opening (fill new_cycle_evidence); otherwise they are Tier 3 APPLIED.",
    }
    summary["annual_watch"] = ap.annual_watch(state["learning"].get("annual_windows", {}),
                                              _load_applied(a.applied), today_ist())
    summary["annual_watch_note"] = ("D20: team-sheet programmes whose next edition is expected within "
                                    f"{ap.WATCH_LEAD_DAYS} days. Check each one's official page this run.")
    write_json(a.out, summary)
    print(f"History: {len(summary['tracked'])} tracked, {len(summary['upcoming'])} upcoming, "
          f"{len(summary['recent_rejections'])} past rejections, {sum(r['applied'] for r in summary['applied'])} "
          f"applied-for on the team sheet, {len(summary['annual_watch'])} on the annual watch -> {a.out}")


def cmd_split_applied(a):
    """D19: split the team sheet rows into slices for the C6-d sibling scouts."""
    ctx = _load_applied(a.applied)
    if not ctx:
        raise Refused("--applied is required: run applied-extract first.")
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for i, rows in enumerate(ap.slices(ctx, a.parts), 1):
        write_json(out / f"C6-d{i}.json", {"slice": f"C6-d{i}", "rows": rows})
        print(f"C6-d{i}: {len(rows)} rows" + (f" (sheet rows {rows[0]['row']}-{rows[-1]['row']})" if rows else ""))


def cmd_status(a):
    state = _load_state(a.state)
    runs = {rid: {"status": r.get("status"), "message_id": r.get("message_id", "")}
            for rid, r in sorted(state["runs"].items())}
    print(json.dumps({"runs": runs, "pending_reconciliation": st.pending_runs(state),
                      "tracked_entries": len(state["entries"])}, indent=2))


def cmd_validate(a):
    run = validate_run(read_json(a.run))
    print(f"Valid run {run['run_id']} ({run['mode']}): {len(run['candidates'])} candidates, "
          f"{len(run['coverage'])} coverage rows.")


def cmd_preview(a):
    run = validate_run(read_json(a.run))
    state = _load_state(a.state)            # a downloaded copy; never uploaded in Research Mode
    _apply_master(state, a.master_context)
    merged = st.merge_run(run, state, _load_applied(a.applied))
    keys = merged["record"]["new_keys"]
    out = Path(a.out)
    info = _write_outputs(out, merged, state, keys, [], preview=True)
    for name in ("txt", "html"):
        tpl = (out / f"email.template.{name}").read_text(encoding="utf-8")
        note = "(not uploaded in Research Mode)"
        (out / f"email-preview.{name}").write_text(digest.fill_links(tpl, note, note, FOLDER_LINK),
                                                   encoding="utf-8")
    write_json(out / "state-preview.json", state)
    c = merged["record"]["counts"]
    print(f"PREVIEW ONLY — nothing uploaded or sent.\nSubject: {info['subject']}\n"
          f"New Tier 1: {c['tier1']} · New Tier 2: {c['tier2']} · Tier 3: {c['tier3']} · "
          f"already tracked: {c['already_tracked']} · already applied: {c.get('applied', 0)} · "
          f"removed from tracker: {c.get('retracted', 0)}\nOutputs: {out}")


def cmd_latest_state(a):
    files = [f for f in _listing(a.listing) if f.get("title", "").startswith("scout-state-")
             and not f.get("trashed")]
    if not files:
        print(json.dumps({"latest": None, "note": "No state yet: first production run starts fresh (--fresh)."}))
        return
    latest = max(files, key=lambda f: (f["createdTime"], f["title"]))
    print(json.dumps({"latest": {"id": latest["id"], "title": latest["title"]}, "count": len(files)}))


def cmd_lock_decide(a):
    print(json.dumps(locks.decide(_listing(a.listing), now_utc(), a.own_title)))


def cmd_lock_title(a):
    print(locks.lock_title(a.run_id))


def cmd_reconcile(a):
    state = _load_state(a.state)
    if a.sent_message_id:
        st.set_run_status(state, a.run_id, "sent", message_id=a.sent_message_id, reconciled=True)
    else:
        st.set_run_status(state, a.run_id, "email_failed", error="Not found in Sent during reconciliation.")
    path = write_json(Path(a.out) / f"scout-state-{a.run_id}-reconciled.json.gz", state, compress=True)
    print(json.dumps({"upload": {"path": str(path), "title": path.name, "file_ref": file_ref(path),
                                 "mime": "application/gzip"}}))


def _gate(run: dict):
    if os.environ.get("SCOUT_PRODUCTION_ENABLED") != "true":
        raise Refused("Production is disabled in this environment (SCOUT_PRODUCTION_ENABLED is not 'true'). "
                      "Use Research Mode: `scout.py preview`.")
    if run["mode"] != "production":
        raise Refused("Run JSON mode is not 'production'.")
    if run["run_id"] != today_ist().isoformat():
        raise Refused(f"Production run_id must be today's IST date ({today_ist()}), got {run['run_id']}.")
    if not run["master"]["available"]:
        raise Refused("Production requires the master export (reviewer rules, calendar, signals).")
    worked = {r["channel"] for r in run["coverage"] if r["status"] in ("checked", "partial")}
    if len(worked) < 6:
        missing = sorted({f"C{i}" for i in range(1, 7)} - worked)
        raise Refused(f"Channels {missing} were not worked at all; publish refused. Report the blocker.")


def cmd_prepare(a):
    run = validate_run(read_json(a.run))
    _gate(run)
    if bool(a.state) == bool(a.fresh):
        raise Refused("Pass exactly one of --state (latest Drive state) or --fresh (no state exists yet).")
    state = _load_state(a.state)
    prior = state["runs"].get(run["run_id"])
    if prior and prior.get("status") in ("sent", "sending"):
        raise Refused(f"Run {run['run_id']} already has status '{prior['status']}'. Do not re-publish; "
                      "if 'sending', reconcile against Gmail Sent first.")
    if st.pending_runs(state):
        raise Refused(f"Runs {st.pending_runs(state)} are 'sending'. Reconcile them against Gmail Sent first.")
    if prior:   # same-day retry after an email failure: start from the pre-failure entries
        state["runs"].pop(run["run_id"])
    _apply_master(state, a.master_context)
    merged = st.merge_run(run, state, _load_applied(a.applied))
    new_keys = merged["record"]["new_keys"]
    carried = st.undelivered_keys(state, new_keys)
    digest_keys = new_keys + carried
    st.set_run_status(state, run["run_id"], "sending", digest_keys=digest_keys)
    out = Path(a.out)
    info = _write_outputs(out, merged, state, digest_keys, carried, preview=False)
    stamp = now_utc().strftime("%H%M%S")
    sending = write_json(out / f"scout-state-{run['run_id']}-{stamp}-sending.json.gz", state, compress=True)
    manifest = {
        "run_id": run["run_id"], "subject": info["subject"], "recipient": CONFIG["recipient"],
        "gmail_sent_query": f'in:sent subject:"viAct Program Scout" subject:"{dt.date.fromisoformat(run["run_id"]):%d %b %Y}"',
        "uploads": {
            "state_sending": {"path": str(sending), "title": sending.name, "mime": "application/gzip",
                              "folder": CONFIG["state_folder_id"]},
            "tracker": {"path": info["tracker"], "title": TRACKER_TITLE, "mime": XLSX_MIME,
                        "folder": CONFIG["scout_folder_id"]},
            "records": {"path": info["records"], "title": RECORDS_TITLE, "mime": XLSX_MIME,
                        "folder": CONFIG["scout_folder_id"]},
        },
        "sheet": {"spreadsheetId": CONFIG.get("tracker_sheet_id", ""), "url": CONFIG.get("tracker_sheet_url", ""),
                  "values_path": str(Path(a.out) / "tracker_values.json"),
                  "note": "P6: write tracker_values.json `values` to `range` with Google Sheets update_values. "
                          "The xlsx tracker is the email attachment only and is not uploaded."},
        "counts": merged["record"]["counts"], "digest_keys": digest_keys, "carried_keys": carried,
    }
    for item in manifest["uploads"].values():
        item["file_ref"] = file_ref(item["path"])
    write_json(out / "manifest.json", manifest)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


def cmd_render_email(a):
    """Re-render only the email templates of a prepared run (state and workbooks are unchanged)."""
    out = Path(a.out)
    manifest = read_json(out / "manifest.json")
    run = validate_run(read_json(a.run))
    state = st.check_state(read_json(manifest["uploads"]["state_sending"]["path"]))
    cl = read_json(out / "classified.json")
    merged = {"run": run, "record": cl["record"], "classified": cl["classified"]}
    subject, text, html = digest.render(merged, state, manifest["digest_keys"], manifest["carried_keys"], preview=False)
    (out / "email.template.txt").write_text(text, encoding="utf-8")
    (out / "email.template.html").write_text(html, encoding="utf-8")
    print(json.dumps({"subject": subject, "html_bytes": len(html.encode()), "text_bytes": len(text.encode())}))


def cmd_finalize(a):
    out = Path(a.out)
    manifest = read_json(out / "manifest.json")
    if not a.tracker_link:
        a.tracker_link = CONFIG.get("tracker_sheet_url") or manifest.get("sheet", {}).get("url", "")
    if not a.tracker_link:
        raise Refused("No tracker link: pass --tracker-link or set tracker_sheet_url in config/drive.json.")
    text = digest.fill_links((out / "email.template.txt").read_text(encoding="utf-8"),
                             a.tracker_link, a.records_link, FOLDER_LINK)
    html = digest.fill_links((out / "email.template.html").read_text(encoding="utf-8"),
                             escape(a.tracker_link, quote=True), escape(a.records_link, quote=True),
                             escape(FOLDER_LINK, quote=True))
    (out / "email.txt").write_text(text, encoding="utf-8")
    (out / "email.html").write_text(html, encoding="utf-8")
    manifest["links"] = {"tracker": a.tracker_link, "records": a.records_link, "folder": FOLDER_LINK}
    manifest["email"] = {"to": [CONFIG["recipient"]], "subject": manifest["subject"],
                         "html_path": str(out / "email.html"), "text_path": str(out / "email.txt"),
                         "attachment": {"filename": TRACKER_TITLE, "mimeType": XLSX_MIME,
                                        "content": file_ref(manifest["uploads"]["tracker"]["path"])}}
    write_json(out / "manifest.json", manifest)
    print(json.dumps(manifest["email"], indent=2, ensure_ascii=False))


def _final_state(a, status: str, **extra):
    out = Path(a.out)
    manifest = read_json(out / "manifest.json")
    state = st.check_state(read_json(manifest["uploads"]["state_sending"]["path"]))
    st.set_run_status(state, manifest["run_id"], status, **extra)
    state["runs"][manifest["run_id"]]["files"] = manifest.get("links", {})
    path = write_json(out / f"scout-state-{manifest['run_id']}-{now_utc():%H%M%S}-{status}.json.gz", state,
                      compress=True)
    manifest["uploads"]["state_final"] = {"path": str(path), "title": path.name, "mime": "application/gzip",
                                          "folder": CONFIG["state_folder_id"], "file_ref": file_ref(path)}
    write_json(out / "manifest.json", manifest)
    print(json.dumps(manifest["uploads"]["state_final"], indent=2))


def cmd_mark_sent(a):
    _final_state(a, "sent", message_id=a.message_id)


def cmd_mark_failed(a):
    _final_state(a, "email_failed", error=a.error[:500])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("master-extract"); s.add_argument("xlsx"); s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_master_extract)
    s = sub.add_parser("validate"); s.add_argument("run"); s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("assemble"); s.add_argument("--run-dir", required=True); s.add_argument("--run-id", required=True)
    s.add_argument("--mode", choices=["research", "production"], required=True); s.add_argument("--master-context")
    s.set_defaults(fn=cmd_assemble)
    s = sub.add_parser("split-batches"); s.add_argument("--run-dir", required=True)
    s.add_argument("--size", type=int, default=75); s.set_defaults(fn=cmd_split_batches)
    s = sub.add_parser("merge-verified"); s.add_argument("--run-dir", required=True); s.set_defaults(fn=cmd_merge_verified)
    s = sub.add_parser("applied-extract"); s.add_argument("values"); s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_applied_extract)
    s = sub.add_parser("history-summary"); s.add_argument("--state"); s.add_argument("--applied"); s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_history_summary)
    s = sub.add_parser("split-applied"); s.add_argument("--applied", required=True)
    s.add_argument("--out-dir", required=True); s.add_argument("--parts", type=int, default=4)
    s.set_defaults(fn=cmd_split_applied)
    s = sub.add_parser("status"); s.add_argument("--state", required=True); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("preview"); s.add_argument("run"); s.add_argument("--out", required=True)
    s.add_argument("--state"); s.add_argument("--master-context"); s.add_argument("--applied"); s.set_defaults(fn=cmd_preview)
    s = sub.add_parser("latest-state"); s.add_argument("--listing", required=True); s.set_defaults(fn=cmd_latest_state)
    s = sub.add_parser("lock-decide"); s.add_argument("--listing", required=True); s.add_argument("--own-title")
    s.set_defaults(fn=cmd_lock_decide)
    s = sub.add_parser("lock-title"); s.add_argument("run_id"); s.set_defaults(fn=cmd_lock_title)
    s = sub.add_parser("reconcile"); s.add_argument("--state", required=True); s.add_argument("--run-id", required=True)
    g = s.add_mutually_exclusive_group(required=True); g.add_argument("--sent-message-id"); g.add_argument("--not-sent", action="store_true")
    s.add_argument("--out", required=True); s.set_defaults(fn=cmd_reconcile)
    s = sub.add_parser("prepare"); s.add_argument("run"); s.add_argument("--out", required=True)
    s.add_argument("--state"); s.add_argument("--fresh", action="store_true"); s.add_argument("--master-context")
    s.add_argument("--applied")
    s.set_defaults(fn=cmd_prepare)
    s = sub.add_parser("render-email"); s.add_argument("run"); s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_render_email)
    s = sub.add_parser("finalize"); s.add_argument("--out", required=True)
    s.add_argument("--tracker-link", default=""); s.add_argument("--records-link", required=True)
    s.set_defaults(fn=cmd_finalize)
    s = sub.add_parser("mark-sent"); s.add_argument("--out", required=True); s.add_argument("--message-id", required=True)
    s.set_defaults(fn=cmd_mark_sent)
    s = sub.add_parser("mark-failed"); s.add_argument("--out", required=True); s.add_argument("--error", required=True)
    s.set_defaults(fn=cmd_mark_failed)
    args = p.parse_args(argv)
    try:
        args.fn(args)
    except (Refused, RunInvalid, st.StateError) as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
