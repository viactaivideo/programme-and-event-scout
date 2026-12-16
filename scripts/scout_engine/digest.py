"""Consolidated email digest (HTML + plain text). Untrusted text is always HTML-escaped."""
from __future__ import annotations

import datetime as dt
from html import escape

from .common import TRACKER_HEADERS
from .model import days_left, rank_key, tracker_row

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


def render(merged: dict, state: dict, digest_keys: list[str], carried_keys: list[str], preview: bool):
    """Return (subject, text, html). Links are placeholders until the Drive upload is done."""
    run, record, classified = merged["run"], merged["record"], merged["classified"]
    run_day = dt.date.fromisoformat(run["run_id"])
    entries = sorted((state["entries"][k] for k in digest_keys), key=rank_key)
    new_rows = [tracker_row(e) for e in entries]
    urgent = [e for e in entries if (d := days_left(e, run_day)) is not None and 0 <= d < 14]
    updated = [state["entries"][k] for k in record["updated_keys"]]
    caveats = [e for e in entries if e["tier"] == 2 and e.get("caveats")]
    tier3 = sorted((c for c in classified if c["tier"] == 3 and c["reason_code"] != "DUPLICATE"),
                   key=lambda c: (c["reason_code"], c["name"].casefold()))
    upcoming = sorted(state["upcoming"].values(), key=lambda u: u["expected_opening"])
    upcoming = [u for u in upcoming if u["last_seen"] == run["run_id"]]
    cov = run["coverage"]
    gaps = [r for r in cov if r["status"] != "checked"]
    partial = bool(gaps) or bool(run["limitations"]) or not run["master"]["available"]
    subj = subject(run["run_id"], entries, preview)

    per_channel = []
    for ch in sorted({r["channel"] for r in cov}):
        rows = [r for r in cov if r["channel"] == ch]
        stat = {s: sum(1 for r in rows if r["status"] == s) for s in ("checked", "partial", "inaccessible", "not-worked")}
        per_channel.append(f"<b>{ch}</b>: {len(rows)} sources/queries — {stat['checked']} checked, "
                           f"{stat['partial']} partial, {stat['inaccessible']} inaccessible, "
                           f"{stat['not-worked']} not worked; {sum(r['items'] for r in rows)} items found")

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
    h.append(_table([tracker_row(e) for e in urgent]))
    h.append(f'<h2 style="{CSS["h2"]}">New opportunities (Tier 1 and Tier 2, ranked)</h2>')
    h.append(_table(new_rows))
    if carried_keys:
        h.append(f"<p><i>Includes {len(carried_keys)} item(s) from an earlier run whose digest was not "
                 f"confirmed as delivered.</i></p>")
    h.append(f'<h2 style="{CSS["h2"]}">Deadline updates for opportunities already in the tracker</h2>')
    h.append(_ul([f"{escape(e['name'])} — now {escape(e['deadline'])} ({_a(e['url'], 'link')})" for e in updated]))
    h.append(f'<h2 style="{CSS["h2"]}">⚠ Verification caveats (Tier 2 — confirm on site)</h2>')
    h.append(_ul([f"<b>{escape(e['name'])}</b>: {escape(e['caveats'])}" for e in caveats]))
    h.append(f'<h2 style="{CSS["h2"]}">🗓 Opening soon / upcoming programmes</h2>')
    h.append(_ul([f"<b>{escape(u['name'])}</b> ({escape(u['owner'])}) — expected {escape(u['expected_opening'])}"
                  f" · {escape(u['basis'])}" + (f" · {_a(u['url'], 'link')}" if u['url'] else "") for u in upcoming]))
    h.append(f'<h2 style="{CSS["h2"]}">Tier 3 — filtered out ({len(tier3)})</h2>')
    h.append(_ul([f"{escape(c['name'])} — <b>{escape(c['reason_code'])}</b>: "
                  f"{escape(c.get('reason') or c.get('caveats') or '')}"
                  + (f" (expected opening {escape(c['expected_opening'])})" if c.get("expected_opening") else "")
                  for c in tier3]))
    if record["counts"]["already_tracked"]:
        h.append(f"<p>{record['counts']['already_tracked']} candidate(s) were already in the tracker and were "
                 f"not repeated.</p>")
    h.append(f'<h2 style="{CSS["h2"]}">New signals (companies to watch)</h2>')
    h.append(_ul([f"<b>{escape(s['company'])}</b>: {escape(s['signal'])}" + (f" · {_a(s['url'], 'source')}" if s['url'] else "")
                  for s in run["signals"]]))
    h.append(f'<h2 style="{CSS["h2"]}">Always-open portals</h2>')
    h.append(_ul([f"{_a(p['url'], p['name'])} — {escape(p['note'])}" for p in run["portals"]]))
    h.append(f'<h2 style="{CSS["h2"]}">Suggested programme owners (for approval into C4)</h2>')
    h.append(_ul([f"<b>{escape(o['owner'])}</b> — {escape(o['programme'])}: {escape(o['why'])}"
                  + (f" · {_a(o['url'], 'link')}" if o['url'] else "") for o in run["suggested_owners"]]))
    h.append(f'<h2 style="{CSS["h2"]}">Research coverage</h2>')
    h.append(_ul(per_channel))
    if gaps:
        h.append("<p><b>Sources not fully read:</b></p>")
        h.append(_ul([f"{escape(r['channel'])} · {escape(r['source'])} — {escape(r['status'])}: {escape(r['note'])}"
                      for r in gaps]))
    if run["limitations"]:
        h.append("<p><b>Limitations:</b></p>" + _ul([escape(x) for x in run["limitations"]]))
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
    t += ["", "VERIFICATION CAVEATS"] + ([f"- {e['name']}: {e['caveats']}" for e in caveats] or ["None."])
    t += ["", "OPENING SOON / UPCOMING"] + ([f"- {u['name']} ({u['owner']}) — {u['expected_opening']} — {u['basis']}"
                                            for u in upcoming] or ["None."])
    t += ["", f"TIER 3 — FILTERED OUT ({len(tier3)})"] + [f"- {c['name']} — {c['reason_code']}: "
                                                          f"{c.get('reason') or c.get('caveats') or ''}" for c in tier3]
    t += ["", "NEW SIGNALS"] + ([f"- {s['company']}: {s['signal']} {s['url']}" for s in run["signals"]] or ["None."])
    t += ["", "ALWAYS-OPEN PORTALS"] + ([f"- {p['name']}: {p['url']} — {p['note']}" for p in run["portals"]] or ["None."])
    t += ["", "SUGGESTED PROGRAMME OWNERS"] + ([f"- {o['owner']} — {o['programme']}: {o['why']} {o['url']}"
                                               for o in run["suggested_owners"]] or ["None."])
    t += ["", "RESEARCH COVERAGE"] + [x.replace("<b>", "").replace("</b>", "") for x in per_channel]
    t += [f"- {r['channel']} · {r['source']} — {r['status']}: {r['note']}" for r in gaps]
    t += [f"- Limitation: {x}" for x in run["limitations"]]
    t += ["", "Nothing was applied for, registered or submitted."]
    return subj, "\n".join(t), html


def fill_links(text: str, tracker: str, records: str, folder: str) -> str:
    return text.replace(LINK_TOKEN, tracker).replace(RECORDS_TOKEN, records).replace(FOLDER_TOKEN, folder)
