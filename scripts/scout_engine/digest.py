"""Consolidated email digest (HTML + plain text). Untrusted text is always HTML-escaped."""
from __future__ import annotations

import datetime as dt
from html import escape

from .common import TRACKER_HEADERS
from .model import clean_caveats, days_left, rank_key, tracker_row

# The email stays well under Gmail's ~102 KB clipping limit: long lists are capped here and given in
# full in the Records workbook (tabs Rejections, Upcoming, Learning and Coverage).
CAP = {"tier3": 25, "upcoming": 25, "signals": 15, "portals": 15, "gaps": 6, "limitations": 12}
# The email is a digest: the full "Relevance to viAct" text lives in the attached tracker. Long cells
# make the message exceed Gmail's clipping limit and too large to pass through the mail connector.
EMAIL_CELL_CHARS = 300
EMAIL_CAVEAT_CHARS = 220

LINK_TOKEN = "{{TRACKER_LINK}}"
RECORDS_TOKEN = "{{RECORDS_LINK}}"
FOLDER_TOKEN = "{{FOLDER_LINK}}"

CSS = {
    "body": "font-family:Jost,'Segoe UI',Arial,sans-serif;font-size:14px;color:#1a1a1a;max-width:1100px",
    "band": "background:#000;color:#fff;padding:16px 20px;border-left:6px solid #f26b42",
    "h1": "font-family:Oxanium,'Courier New',monospace;font-size:22px;margin:0;color:#fff",
    "h2": "font-family:Oxanium,'Courier New',monospace;font-size:17px;color:#f26b42;"
          "border-bottom:2px solid #5fc4b3;padding-bottom:4px;margin-top:28px",
    "table": "border-collapse:collapse;width:100%;font-size:13px",
    "th": "background:#000;color:#fff;text-align:left;padding:7px;border:1px solid #333",
    "td": "padding:7px;border:1px solid #ddd;vertical-align:top",
    "a": "color:#4a9ed7",
    "note": "background:#fff4ef;border-left:4px solid #f26b42;padding:8px 12px",
}


def subject(run_id: str, new_entries: list[dict], preview: bool) -> str:
    day = dt.date.fromisoformat(run_id)
    t1 = sum(1 for e in new_entries if e["tier"] == 1)
    t2 = sum(1 for e in new_entries if e["tier"] == 2)
    text = (f"[viAct Program Scout] {day:%a, %d %b %Y} — {len(new_entries)} Opportunities Found "
            f"(T1: {t1}, T2: {t2})")
    return ("[PREVIEW — NOT SENT] " + text) if preview else text


def _a(url: str, label: str | None = None) -> str:
    return f'<a style="{CSS["a"]}" href="{escape(url, quote=True)}">{escape(label or url)}</a>'


def _table(rows: list[list[str]]) -> str:
    if not rows:
        return "<p>None.</p>"
    head = "".join(f'<th style="{CSS["th"]}">{escape(h)}</th>' for h in TRACKER_HEADERS)
    body = ""
    for name, url, rel, deadline in rows:
        body += (f'<tr><td style="{CSS["td"]}"><b>{escape(name)}</b></td><td style="{CSS["td"]}">{_a(url)}</td>'
                 f'<td style="{CSS["td"]}">{escape(rel)}</td><td style="{CSS["td"]}">{escape(deadline)}</td></tr>')
    return f'<table style="{CSS["table"]}"><tr>{head}</tr>{body}</table>'


def _ul(items: list[str]) -> str:
    if not items:
        return "<p>None reported.</p>"
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def _tsv(rows):
    clean = lambda v: str(v).replace("\t", " ").replace("\n", " ")
    return "\n".join("\t".join(clean(v) for v in r) for r in [TRACKER_HEADERS, *rows])


def shorten(text: str, limit: int = EMAIL_CELL_CHARS) -> str:
    """Cut text for the email at a sentence or word boundary; the workbook keeps the full text."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in (". ", "; ", ", ", " "):
        i = cut.rfind(sep)
        if i >= limit // 2:
            cut = cut[:i + (1 if sep == ". " else 0)]
            break
    return cut.rstrip(" ,;") + " …"


def email_row(e: dict) -> list[str]:
    name, url, relevance, deadline = tracker_row(e)
    return [name, url, shorten(relevance), deadline]


def _more(total: int, shown: int, tab: str) -> str:
    return f"… and {total - shown} more in the Records workbook, tab {tab}." if total > shown else ""


def _sheet_status(c: dict) -> str:
    ts = c["team_sheet"]
    who = f", {ts['assigned']}" if ts.get("assigned") else ""
    return f"status {ts['status'] or 'blank'}{who}"


def render(merged: dict, state: dict, digest_keys: list[str], carried_keys: list[str], preview: bool):
    """Return (subject, text, html). Links are placeholders until the Drive upload is done."""
    run, record, classified = merged["run"], merged["record"], merged["classified"]
    run_day = dt.date.fromisoformat(run["run_id"])
    entries = sorted((state["entries"][k] for k in digest_keys), key=rank_key)
    new_rows = [email_row(e) for e in entries]
    urgent = [e for e in entries if (d := days_left(e, run_day)) is not None and 0 <= d < 14]
    updated = [state["entries"][k] for k in record["updated_keys"]]
    retracted = [state["rejections"][k] for k in record.get("retracted_keys", []) if k in state["rejections"]]
    caveats = [e for e in entries if e["tier"] == 2 and e.get("caveats")]
    on_sheet_codes = ("APPLIED", "ON-SHEET")      # D15 / D22: on the team task sheet, never in the tracker
    already_applied = sorted((c for c in classified if c["reason_code"] in on_sheet_codes),
                             key=lambda c: (not c.get("new_edition"), c["name"].casefold()))
    tier3_all = [c for c in classified if c["tier"] == 3 and c["reason_code"] != "DUPLICATE"]
    t3_codes: dict[str, int] = {}
    for c in tier3_all:
        t3_codes[c["reason_code"]] = t3_codes.get(c["reason_code"], 0) + 1
    # Near misses first: held back only by verification, then by score.
    tier3 = sorted((c for c in tier3_all if c["kind"] != "news" and c["reason_code"] not in on_sheet_codes),
                   key=lambda c: (c["reason_code"] != "UNVERIFIED", -c["score"], c["name"].casefold()))
    tier3 = tier3[:CAP["tier3"]]
    t3_summary = ", ".join(f"{k} {v}" for k, v in sorted(t3_codes.items(), key=lambda kv: -kv[1]))
    upcoming = sorted(state["upcoming"].values(), key=lambda u: u["expected_opening"])
    upcoming_all = [u for u in upcoming if u["last_seen"] == run["run_id"]]
    upcoming = upcoming_all[:CAP["upcoming"]]
    signals, portals = run["signals"][:CAP["signals"]], run["portals"][:CAP["portals"]]
    limitations = list(dict.fromkeys(run["limitations"]))
    cov = run["coverage"]
    gaps = [r for r in cov if r["status"] != "checked"]
    partial = bool(gaps) or bool(limitations) or not run["master"]["available"]
    subj = subject(run["run_id"], entries, preview)

    per_channel = []
    for ch in sorted({r["channel"] for r in cov}):
        rows = [r for r in cov if r["channel"] == ch]
        stat = {s: sum(1 for r in rows if r["status"] == s) for s in ("checked", "partial", "inaccessible", "not-worked")}
        missed = [r["source"] for r in rows if r["status"] in ("inaccessible", "not-worked")]
        per_channel.append(f"<b>{ch}</b>: {len(rows)} sources/queries — {stat['checked']} checked, "
                           f"{stat['partial']} partial, {stat['inaccessible']} inaccessible, "
                           f"{stat['not-worked']} not worked; {sum(r['items'] for r in rows)} items found"
                           + (f". Not read: {escape('; '.join(missed[:CAP['gaps']]))}"
                              + (f" (+{len(missed) - CAP['gaps']} more)" if len(missed) > CAP["gaps"] else "")
                              if missed else ""))

    h = [f'<div style="{CSS["body"]}">',
         f'<div style="{CSS["band"]}"><p style="{CSS["h1"]}">viAct Program Scout — {run_day:%A, %d %B %Y}</p>'
         f'<p style="margin:6px 0 0;color:#5fc4b3">{len(entries)} new opportunities '
         f'(Tier 1: {sum(e["tier"] == 1 for e in entries)}, Tier 2: {sum(e["tier"] == 2 for e in entries)}) · '
         f'{len(urgent)} closing within 14 days</p></div>']
    if preview:
        h.append(f'<p style="{CSS["note"]}"><b>Research Mode preview.</b> Nothing was sent and no shared file '
                 f'was changed.</p>')
    if partial:
        h.append(f'<p style="{CSS["note"]}"><b>Coverage was partial this run:</b> {len(gaps)} sources or queries '
                 f'could not be fully read{"; master sheet unavailable" if not run["master"]["available"] else ""}. '
                 f'See the coverage report below.</p>')
    h.append(f'<p>Shared tracker: {_a(LINK_TOKEN, "viAct_Opportunity_Tracker.xlsx")} (also attached) · '
             f'Records: {_a(RECORDS_TOKEN, "viAct_Opportunity_Scout_Records.xlsx")} · '
             f'Folder: {_a(FOLDER_TOKEN, "viAct Opportunity Scout")}</p>')

    h.append(f'<h2 style="{CSS["h2"]}">⚡ ACT NOW — closing in under 14 days</h2>')
    h.append(_table([email_row(e) for e in urgent]))
    h.append(f'<h2 style="{CSS["h2"]}">New opportunities (Tier 1 and Tier 2, ranked)</h2>')
    h.append(_table(new_rows))
    h.append("<p><i>Relevance text is shortened in this email; the full text and caveats are in the attached "
             "tracker and the Records workbook.</i></p>")
    if carried_keys:
        h.append(f"<p><i>Includes {len(carried_keys)} item(s) from an earlier run whose digest was not "
                 f"confirmed as delivered.</i></p>")
    h.append(f'<h2 style="{CSS["h2"]}">Deadline updates for opportunities already in the tracker</h2>')
    h.append(_ul([f"{escape(e['name'])} — now {escape(e['deadline'])} ({_a(e['url'], 'link')})" for e in updated]))
    if retracted:
        h.append(f'<h2 style="{CSS["h2"]}">Removed from the tracker (tenders D14 / on the team task sheet D15, D22)</h2>')
        h.append(_ul([f"{escape(e['name'])} — {escape(e['reason'].split('. ')[0])} ({_a(e['url'], 'link')})" for e in retracted]))
    if already_applied:
        h.append(f'<h2 style="{CSS["h2"]}">Skipped — already on the team task sheet (D15, D22)</h2>')
        h.append(_ul([f"{'<b>NEW EDITION</b> ' if c.get('new_edition') else ''}{escape(c['name'])} — "
                      f"row {c['team_sheet']['row']}, {escape(_sheet_status(c))} ({_a(c['url'], 'link')})"
                      for c in already_applied]))
    h.append(f'<h2 style="{CSS["h2"]}">⚠ Verification caveats (Tier 2 — confirm on site)</h2>')
    h.append(_ul([f"<b>{escape(e['name'])}</b>: {escape(shorten(clean_caveats(e['caveats']), EMAIL_CAVEAT_CHARS))}"
                  for e in caveats]))
    h.append(f'<h2 style="{CSS["h2"]}">🗓 Opening soon / upcoming programmes</h2>')
    h.append(_ul([f"<b>{escape(u['name'])}</b> ({escape(u['owner'])}) — expected {escape(u['expected_opening'])}"
                  f" · {escape(shorten(u['basis'], EMAIL_CAVEAT_CHARS))}" + (f" · {_a(u['url'], 'link')}" if u['url'] else "") for u in upcoming]))
    if len(upcoming_all) > len(upcoming):
        h.append(f"<p><i>{_more(len(upcoming_all), len(upcoming), 'Upcoming')}</i></p>")
    h.append(f'<h2 style="{CSS["h2"]}">Tier 3 — filtered out ({len(tier3_all)})</h2>')
    h.append(f"<p>By reason: {escape(t3_summary) or 'none'}. Closest misses first:</p>")
    h.append(_ul([f"{escape(c['name'])} — <b>{escape(c['reason_code'])}</b>: "
                  f"{escape(shorten(c.get('reason') or c.get('caveats') or '', EMAIL_CAVEAT_CHARS))}"
                  + (f" (expected opening {escape(c['expected_opening'])})" if c.get("expected_opening") else "")
                  for c in tier3]))
    if _more(len(tier3_all), len(tier3), "Rejections"):
        h.append(f"<p><i>{_more(len(tier3_all), len(tier3), 'Rejections')}</i></p>")
    if record["counts"]["already_tracked"]:
        h.append(f"<p>{record['counts']['already_tracked']} candidate(s) were already in the tracker and were "
                 f"not repeated.</p>")
    h.append(f'<h2 style="{CSS["h2"]}">New signals (companies to watch)</h2>')
    h.append(_ul([f"<b>{escape(s['company'])}</b>: {escape(s['signal'])}" + (f" · {_a(s['url'], 'source')}" if s['url'] else "")
                  for s in signals]))
    h.append(f'<h2 style="{CSS["h2"]}">Always-open portals</h2>')
    h.append(_ul([f"{_a(p['url'], p['name'])} — {escape(p['note'])}" for p in portals]))
    h.append(f'<h2 style="{CSS["h2"]}">Suggested programme owners (for approval into C4)</h2>')
    h.append(_ul([f"<b>{escape(o['owner'])}</b> — {escape(o['programme'])}: {escape(o['why'])}"
                  + (f" · {_a(o['url'], 'link')}" if o['url'] else "") for o in run["suggested_owners"]]))
    h.append(f'<h2 style="{CSS["h2"]}">Research coverage</h2>')
    h.append(_ul(per_channel))
    if gaps:
        h.append(f"<p><i>Every source with its status and note is in the Records workbook, tab Coverage.</i></p>")
    if limitations:
        h.append("<p><b>Limitations:</b></p>" + _ul([escape(x) for x in limitations[:CAP["limitations"]]]))
        if len(limitations) > CAP["limitations"]:
            h.append(f"<p><i>{_more(len(limitations), CAP['limitations'], 'Coverage')}</i></p>")
    h.append('<p style="color:#666;font-size:12px;margin-top:28px">Generated by the viAct Opportunity '
             'Intelligence Agent. Nothing was applied for, registered or submitted. Verify every deadline on the '
             'official page before acting. · <i>viAct to save lives</i></p></div>')
    html = "\n".join(h)

    t = [subj, "", f"Shared tracker: {LINK_TOKEN}", f"Records: {RECORDS_TOKEN}", f"Folder: {FOLDER_TOKEN}"]
    if partial:
        t.append(f"COVERAGE PARTIAL: {len(gaps)} sources/queries not fully read (see coverage).")
    t += ["", "ACT NOW (closing in <14 days)"] + [f"- {e['name']} — {e['deadline']} — {e['url']}" for e in urgent or []]
    if not urgent:
        t.append("None.")
    t += ["", "NEW OPPORTUNITIES (tab-separated, paste-ready)", _tsv(new_rows), "",
          "DEADLINE UPDATES"] + ([f"- {e['name']} — {e['deadline']}" for e in updated] or ["None."])
    if retracted:
        t += ["", "REMOVED FROM THE TRACKER (tenders D14 / on the team task sheet D15, D22)"] + [f"- {e['name']} — {e['reason'].split('. ')[0]} — {e['url']}" for e in retracted]
    if already_applied:
        t += ["", "SKIPPED — ALREADY ON THE TEAM TASK SHEET (D15, D22)"] + [
            f"- {'NEW EDITION ' if c.get('new_edition') else ''}{c['name']} — row {c['team_sheet']['row']}, "
            f"{_sheet_status(c)} — {c['url']}" for c in already_applied]
    t += ["", "VERIFICATION CAVEATS"] + ([f"- {e['name']}: {shorten(clean_caveats(e['caveats']), EMAIL_CAVEAT_CHARS)}"
                                         for e in caveats] or ["None."])
    t += ["", "OPENING SOON / UPCOMING"] + ([f"- {u['name']} ({u['owner']}) — {u['expected_opening']} — {shorten(u['basis'], EMAIL_CAVEAT_CHARS)}"
                                            for u in upcoming] or ["None."])
    t += [x for x in [_more(len(upcoming_all), len(upcoming), "Upcoming")] if x]
    t += ["", f"TIER 3 — FILTERED OUT ({len(tier3_all)}) — by reason: {t3_summary or 'none'}"]
    t += [f"- {c['name']} — {c['reason_code']}: {shorten(c.get('reason') or c.get('caveats') or '', EMAIL_CAVEAT_CHARS)}" for c in tier3]
    t += [x for x in [_more(len(tier3_all), len(tier3), "Rejections")] if x]
    t += ["", "NEW SIGNALS"] + ([f"- {s['company']}: {s['signal']} {s['url']}" for s in signals] or ["None."])
    t += ["", "ALWAYS-OPEN PORTALS"] + ([f"- {p['name']}: {p['url']} — {p['note']}" for p in portals] or ["None."])
    t += ["", "SUGGESTED PROGRAMME OWNERS"] + ([f"- {o['owner']} — {o['programme']}: {o['why']} {o['url']}"
                                               for o in run["suggested_owners"]] or ["None."])
    t += ["", "RESEARCH COVERAGE"] + [x.replace("<b>", "").replace("</b>", "") for x in per_channel]
    t += [f"- Limitation: {x}" for x in limitations[:CAP["limitations"]]]
    t += ["Full source-by-source coverage: Records workbook, tab Coverage."] if gaps else []
    t += ["", "Nothing was applied for, registered or submitted."]
    return subj, "\n".join(t), html


def fill_links(text: str, tracker: str, records: str, folder: str) -> str:
    return text.replace(LINK_TOKEN, tracker).replace(RECORDS_TOKEN, records).replace(FOLDER_TOKEN, folder)
