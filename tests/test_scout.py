"""Offline tests: synthetic fixtures only (no real opportunities, no master data, no network)."""
import copy
import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import scout  # noqa: E402
from scout_engine import digest, locks, master, model, state as st  # noqa: E402
from scout_engine.common import CONFIG, MASTER_ID, TRACKER_HEADERS, read_json, today_ist  # noqa: E402
from scout_engine.workbook import records_bytes, sheet_text, tracker_bytes, tracker_values  # noqa: E402

TODAY = today_ist()


def cand(**kw):
    c = dict(name="TEST Pilot Challenge", owner="Example Corp", programme_key="example corp pilot",
             edition="2027", new_cycle_evidence="", kind="opportunity", url="https://example.com/pilot",
             place="Singapore", type="Corporate Pilot Challenge", engagement_type="Funded pilot",
             business_impact="Paid PoC with a named owner.", relevance="TEST ONLY — fixture relevance.",
             deadline=(TODAY + dt.timedelta(days=40)).isoformat(), deadline_note="23:59 SGT",
             expected_opening="", lookalike="PortXL", channels=["C4"],
             filters={f"F{i}": "pass" for i in range(1, 8)}, reason="", caveats="",
             evidence=[{"url": "https://example.com/pilot", "finding": "Fixture only"}],
             score_components=dict(engagement=30, theme=25, geography=20, verification=15, effort=10))
    c.update(kw)
    return c


def run(*cands, mode="research", run_id=None):
    return {"run_id": run_id or TODAY.isoformat(), "mode": mode,
            "master": {"available": True, "sha256": "x", "note": "fixture"},
            "candidates": list(cands),
            "coverage": [dict(channel=f"C{i}", source="Fixture", status="checked", items=0, note="")
                         for i in range(1, 7)],
            "opening_soon": [], "signals": [], "portals": [], "suggested_owners": [], "limitations": []}


def quiet(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = fn(*args)
    return code, out.getvalue(), err.getvalue()


class Classification(unittest.TestCase):
    def test_tier1_and_priority(self):
        c = model.classify(cand())
        self.assertEqual((c["tier"], c["score"], model.priority(c)), (1, 100, "Critical"))
        c = model.classify(cand(score_components=dict(engagement=18, theme=15, geography=20, verification=15, effort=10)))
        self.assertEqual((c["tier"], c["score"], model.priority(c)), (1, 78, "High"))

    def test_tier2_score_band_and_single_unverified(self):
        c = model.classify(cand(score_components=dict(engagement=12, theme=15, geography=12, verification=15, effort=5)))
        self.assertEqual((c["tier"], c["score"], model.priority(c)), (2, 59, "Medium"))
        c = model.classify(cand(deadline="Deadline not confirmed", caveats="Deadline not published"))
        self.assertEqual(c["tier"], 2)
        c = model.classify(cand(filters={**cand()["filters"], "F4": "unknown"}, caveats="Fee unclear"))
        self.assertEqual(c["tier"], 2)

    def test_tier3_codes(self):
        self.assertEqual(model.classify(cand(filters={**cand()["filters"], "F4": "fail"}, reason="Fee"))["reason_code"], "FEE")
        both = {**cand()["filters"], "F1": "fail", "F5": "fail"}
        self.assertEqual(model.classify(cand(filters=both, reason="x"))["reason_code"], "NOT-OPEN, TRAVEL")
        self.assertEqual(model.classify(cand(kind="news"))["reason_code"], "NEWS")
        two = {**cand()["filters"], "F2": "unknown", "F4": "unknown"}
        self.assertEqual(model.classify(cand(filters=two, caveats="x"))["reason_code"], "UNVERIFIED")
        self.assertEqual(model.classify(cand(filters={**cand()["filters"], "F3": "unknown"}, caveats="x"))["reason_code"], "UNVERIFIED")
        low = dict(engagement=12, theme=5, geography=6, verification=15, effort=10)
        self.assertEqual(model.classify(cand(score_components=low))["reason_code"], "LOW-SCORE")

    def test_timeline(self):
        mk = lambda d: model.timeline(cand(deadline=(TODAY + dt.timedelta(days=d)).isoformat()), TODAY)
        self.assertTrue(mk(5).startswith("⚡"))
        self.assertTrue(mk(20).startswith("⏳"))
        self.assertTrue(mk(45).startswith("🗓"))

    def test_remark_and_reference_row(self):
        c = model.classify(cand(channels=["C5", "C2"]))
        r = model.remark(c)
        self.assertTrue(r.startswith("✅ Link verified — registration open."))
        self.assertIn("Lookalike: PortXL", r)
        self.assertIn("Found via: C2, C5", r)
        self.assertIn("🎯 Action: Apply before", r)
        self.assertEqual(len(model.reference_row(c, TODAY)), 13)

    def test_caveat_prefix_not_doubled(self):
        c = model.classify(cand(caveats="⚠ Confirm on site: (1) the fee", filters={**{f"F{i}": "pass" for i in range(1, 8)},
                                                                                 "F4": "unknown"}))
        row = model.tracker_row(c)
        self.assertTrue(row[2].startswith("⚠ Confirm on site: (1) the fee — "))


class Validation(unittest.TestCase):
    def test_valid(self):
        model.validate_run(run(cand()))

    def test_rejections(self):
        bad = run(); bad["coverage"].pop()
        self.assertRaises(model.RunInvalid, model.validate_run, bad)
        past = cand(deadline=(TODAY - dt.timedelta(days=1)).isoformat())
        self.assertRaises(model.RunInvalid, model.validate_run, run(past))
        self.assertRaises(model.RunInvalid, model.validate_run,
                          run(cand(filters={**cand()["filters"], "F4": "fail"})))
        self.assertRaises(model.RunInvalid, model.validate_run, run(cand(deadline="Deadline not confirmed")))
        self.assertRaises(model.RunInvalid, model.validate_run, run(cand(url="javascript:alert(1)")))
        self.assertRaises(model.RunInvalid, model.validate_run, run(cand(deadline="soon")))
        blocked = run(); blocked["coverage"][0].update(status="inaccessible", note="")
        self.assertRaises(model.RunInvalid, model.validate_run, blocked)


class Dedup(unittest.TestCase):
    def test_new_then_tracked_then_new_cycle(self):
        s = st.new_state()
        self.assertEqual(len(st.merge_run(run(cand()), s)["record"]["new_keys"]), 1)
        again = st.merge_run(run(cand(url="https://www.example.com/pilot/?utm_source=x")), s)
        self.assertEqual(again["record"]["new_keys"], [])
        self.assertEqual(again["record"]["counts"]["already_tracked"], 1)
        no_evidence = st.merge_run(run(cand(edition="2028")), s)
        self.assertEqual(no_evidence["record"]["new_keys"], [], "edition change needs evidence")
        nxt = st.merge_run(run(cand(edition="2028", name="TEST Pilot Challenge 2028",
                                    new_cycle_evidence="2028 call open on official page")), s)
        self.assertEqual(len(nxt["record"]["new_keys"]), 1)
        self.assertEqual(len(s["entries"]), 2)
        e = s["entries"][nxt["record"]["new_keys"][0]]
        self.assertTrue(model.display_name(e).startswith("NEW CYCLE — "))

    def test_deadline_update_keeps_row(self):
        s = st.new_state()
        st.merge_run(run(cand()), s)
        later = (TODAY + dt.timedelta(days=60)).isoformat()
        r = st.merge_run(run(cand(deadline=later)), s)
        self.assertEqual(len(r["record"]["updated_keys"]), 1)
        self.assertEqual(list(s["entries"].values())[0]["deadline"], later)
        self.assertEqual(len(s["entries"]), 1)

    def test_within_run_sightings_merge(self):
        s = st.new_state()
        r = st.merge_run(run(cand(channels=["C2"]), cand(channels=["C5"],
                             evidence=[{"url": "https://example.com/x", "finding": "Second sighting"}])), s)
        self.assertEqual(len(r["classified"]), 1)
        self.assertEqual(r["classified"][0]["channels"], ["C2", "C5"])
        self.assertEqual(len(r["classified"][0]["evidence"]), 2)

    def test_shared_url_does_not_merge_different_programmes(self):
        s = st.new_state()
        sheet = f"https://docs.google.com/spreadsheets/d/{MASTER_ID}"
        article = "https://news.example.org/two-calls"
        r = st.merge_run(run(
            cand(programme_key="a track", name="TEST A", url=article),
            cand(programme_key="b track", name="TEST B", url=article),
            cand(programme_key="c sheet", name="TEST C", owner="C Org", url=sheet),
            cand(programme_key="d sheet", name="TEST D", owner="D Org", url=sheet)), s)
        self.assertEqual(len(r["classified"]), 4)
        self.assertEqual(len(s["entries"]), 4)
        # Across runs, a different key with the same URL needs the same owner to match.
        again = st.merge_run(run(cand(programme_key="renamed key", name="TEST A renamed", url=article)), s)
        self.assertEqual(again["record"]["counts"]["already_tracked"], 1)
        other = st.merge_run(run(cand(programme_key="x", name="TEST X", owner="Other Org", url=article)), s)
        self.assertEqual(len(other["record"]["new_keys"]), 1)

    def test_tier3_recorded_not_tracked(self):
        s = st.new_state()
        closed = cand(filters={**cand()["filters"], "F1": "fail"}, reason="Closed", expected_opening="2027-03")
        st.merge_run(run(closed), s)
        self.assertEqual(s["entries"], {})
        self.assertEqual(len(s["rejections"]), 1)
        self.assertEqual(len(s["upcoming"]), 1)


class Workbooks(unittest.TestCase):
    def test_tracker_exact_columns_and_safety(self):
        s = st.new_state()
        st.merge_run(run(cand(relevance="=HYPERLINK(\"http://evil\")")), s)
        wb = load_workbook(io.BytesIO(tracker_bytes(st.tracker_entries(s))))
        ws = wb.active
        self.assertEqual([c.value for c in ws[1]], TRACKER_HEADERS)
        self.assertEqual(ws.max_column, 4)
        self.assertEqual(ws["C2"].data_type, "s")
        self.assertEqual(ws["B2"].hyperlink.target, "https://example.com/pilot")
        self.assertIsInstance(ws["D2"].value, dt.datetime)

    def test_rows_append_in_order(self):
        s = st.new_state()
        st.merge_run(run(cand(name="A first", programme_key="a", url="https://a.example/")), s)
        st.merge_run(run(cand(name="B second", programme_key="b", url="https://b.example/",
                              score_components=dict(engagement=30, theme=25, geography=20, verification=15, effort=10))), s)
        ws = load_workbook(io.BytesIO(tracker_bytes(st.tracker_entries(s)))).active
        self.assertEqual([ws["A2"].value, ws["A3"].value], ["A first", "B second"])

    def test_new_marker_moves_with_each_run(self):
        s = st.new_state()
        st.merge_run(run(cand(name="A first", programme_key="a", url="https://a.example/")), s)
        later = run(cand(name="B second", programme_key="b", url="https://b.example/"))
        later["run_id"] = "2026-12-24"
        st.merge_run(later, s)
        ws = load_workbook(io.BytesIO(tracker_bytes(st.tracker_entries(s), "2026-12-24"))).active
        self.assertEqual([ws["A2"].value, ws["A3"].value], ["A first", "[NEW] B second"])
        ws = load_workbook(io.BytesIO(tracker_bytes(st.tracker_entries(s), TODAY.isoformat()))).active
        self.assertEqual([ws["A2"].value, ws["A3"].value], ["[NEW] A first", "B second"])
        ws = load_workbook(io.BytesIO(tracker_bytes(st.tracker_entries(s)))).active
        self.assertEqual(ws["A3"].value, "B second")

    def test_sheet_values_match_tracker_and_stay_text(self):
        s = st.new_state()
        st.merge_run(run(cand(name="=HYPERLINK(\"http://evil\")", relevance="+1 pilot", deadline="2027-01-31")), s)
        values = tracker_values(st.tracker_entries(s), TODAY.isoformat())
        self.assertEqual(values[0], TRACKER_HEADERS)
        self.assertEqual(len(values), 2)
        self.assertTrue(values[1][0].startswith("[NEW] ="))       # marker first, so the cell is plain text
        self.assertEqual(sheet_text("=HYPERLINK(1)"), "'=HYPERLINK(1)")  # unmarked formula-like text is quoted
        self.assertEqual(values[1][2][:2], "'+")                   # leading + is neutralised
        self.assertEqual(values[1][3], "2027-01-31")               # ISO deadline left bare so Sheets stores a date
        self.assertEqual(sheet_text("12/01/2027"), "'12/01/2027")
        self.assertEqual(sheet_text("Rolling applications"), "Rolling applications")

    def test_records_tabs(self):
        s = st.new_state()
        st.merge_run(run(cand(), cand(name="Closed one", programme_key="c", url="https://c.example/",
                                      filters={**cand()["filters"], "F1": "fail"}, reason="Closed")), s)
        st.set_run_status(s, TODAY.isoformat(), "sent", digest_keys=[])
        wb = load_workbook(io.BytesIO(records_bytes(s)))
        self.assertEqual(wb.sheetnames, ["Scoring", "Eligibility", "Rejections", "Evidence", "Upcoming",
                                         "Learning", "Runs", "Coverage"])
        self.assertEqual(wb["Scoring"].max_row, 3)


class Digest(unittest.TestCase):
    def test_subject_and_escaping(self):
        s = st.new_state()
        soon = (TODAY + dt.timedelta(days=5)).isoformat()
        m = st.merge_run(run(cand(name="<script>x</script>", deadline=soon)), s)
        subj, text, html = digest.render(m, s, m["record"]["new_keys"], [], preview=False)
        self.assertRegex(subj, r"^\[viAct Program Scout\] \w{3}, \d{2} \w{3} \d{4} — 1 Opportunities Found \(T1: 1, T2: 0\)$")
        self.assertNotIn("<script>", html)
        self.assertIn("ACT NOW", html)
        self.assertIn("\t".join(TRACKER_HEADERS), text)
        self.assertTrue(digest.subject(TODAY.isoformat(), [], True).startswith("[PREVIEW — NOT SENT]"))

    def test_large_run_stays_under_gmail_clip_limit(self):
        s = st.new_state()
        big = run(*[cand(programme_key=f"k{i}", name=f"TEST closed {i}", owner=f"Org {i}",
                         url=f"https://example.com/p{i}", filters={**{f"F{j}": "pass" for j in range(1, 8)},
                                                                   "F1": "fail"},
                         reason="Closed. " * 30, expected_opening="2027-06") for i in range(400)])
        big["coverage"] += [dict(channel="C5", source=f"Query {i} " + "x" * 80, status="not-worked", items=0,
                                 note="Search budget exhausted. " * 10) for i in range(600)]
        big["limitations"] = [f"Limitation {i} " + "y" * 200 for i in range(60)]
        m = st.merge_run(big, s)
        _, text, html = digest.render(m, s, m["record"]["new_keys"], [], preview=True)
        self.assertLess(len(html.encode()), 90_000)
        self.assertLess(len(text.encode()), 90_000)
        self.assertIn("tab Rejections", html)
        wb = load_workbook(io.BytesIO(records_bytes(s)))
        self.assertEqual(wb["Coverage"].max_row, 1 + 6 + 600 + 60)


class EmailSize(unittest.TestCase):
    def test_long_tier2_rows_keep_email_small(self):
        s = st.new_state()
        big = run(*[cand(programme_key=f"t{i}", name=f"Programme {i}", owner=f"Org {i}", score=80,
                         url=f"https://example.com/t{i}", filters={**{f"F{j}": "pass" for j in range(1, 8)},
                                                                   "F4": "unknown"},
                         caveats="Fee not stated on the official page. " * 12,
                         relevance="Matches viAct PPE and red-zone monitoring on live sites. " * 15)
                    for i in range(40)])
        m = st.merge_run(big, s)
        _, text, html = digest.render(m, s, m["record"]["new_keys"], [], preview=False)
        self.assertLess(len(html.encode()), 60_000)
        self.assertLess(len(text.encode()), 60_000)
        self.assertIn("shortened in this email", html)
        self.assertEqual(digest.shorten("short"), "short")
        self.assertTrue(digest.shorten("Alpha beta. " * 60).endswith(" …"))


class Locks(unittest.TestCase):
    now = dt.datetime(2026, 12, 17, 3, 35, tzinfo=dt.timezone.utc)

    def f(self, title, minutes_ago):
        return {"id": title, "title": title,
                "createdTime": (self.now - dt.timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")}

    def test_protocol(self):
        self.assertEqual(locks.decide([], self.now)["decision"], "CREATE")
        self.assertEqual(locks.decide([self.f("lock-a", 10)], self.now)["decision"], "STOP")
        stale = locks.decide([self.f("lock-old", 400)], self.now)
        self.assertEqual((stale["decision"], stale["stale_ids"]), ("CREATE", ["lock-old"]))
        both = [self.f("lock-mine", 1), self.f("lock-other", 2)]
        self.assertEqual(locks.decide(both, self.now, "lock-mine")["decision"], "STOP")
        self.assertEqual(locks.decide(both, self.now, "lock-other")["decision"], "PROCEED")
        self.assertEqual(locks.decide([], self.now, "lock-mine")["decision"], "STOP")


class Master(unittest.TestCase):
    def synthetic(self, path, drop_tab=None):
        wb = Workbook(); wb.remove(wb.active)
        mr = wb.create_sheet("Master Report")
        hdr = ["Rank", "Name", "Source", "Place", "Type", "Date / Deadline", "Master Score (/100)", "Priority",
               "Business Impact", "Engagement Type", "Owner", "Timeline", "Official Link", "Remark",
               "Current Application Status (Open/Closed)", "Status", "Passed to", "Remarks"]
        mr.append(hdr)
        row = lambda name, status, remark, typ="Accelerator": [1, name, "", "", typ, "", "", "", "", "", "", "",
                                                               "https://x.example/", "", "", status, "", remark]
        mr.append(row("Fee Award", "Rejected", "Paid"))
        mr.append(row("Old Prog", "Skip", "Not relelvent"))
        mr.append(row("Watch Me", "Monitor", "To be opened for next cycle"))
        mr.append(row("Corp X partners with Hub Y", "", "News", "Media / PR"))
        for tab in ("Programs & Awards", "Events", "Wishlist", "Master Report Archive"):
            if tab == drop_tab:
                continue
            ws = wb.create_sheet(tab)
            ws.append(["Name", "Place", "Date of Registration", "Type", "Official Link", "Relevance (1–10)",
                       "Paid / Unpaid", "Remark", "Source", "Next Cycle Estimate"])
            if tab == "Wishlist":
                ws.append(["Expo Z", "", "", "Expo / Exhibition", "https://z.example/", "", "", "", "Events",
                           dt.datetime(2027, 6, 1)])
        wb.save(path)

    def test_extract(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.xlsx"; self.synthetic(p)
            ctx = master.extract(p, TODAY)
        self.assertEqual(ctx["rule_summary"], {"FEE": 1, "THEME": 1})
        names = {c["name"]: c for c in ctx["calendar"]}
        self.assertIn("Watch Me", names)
        self.assertEqual(names["Expo Z"]["category"], "event")
        self.assertEqual(names["Expo Z"]["estimate"], "2027-06-01")
        self.assertIn("Corp X partners with Hub Y", [s["name"] for s in ctx["signals"]])
        self.assertNotIn("dedup", json.dumps(ctx).lower().replace("not for dedup", ""))

    def test_missing_tab(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.xlsx"; self.synthetic(p, drop_tab="Wishlist")
            self.assertRaises(RuntimeError, master.extract, p, TODAY)


class BatchCli(unittest.TestCase):
    def test_split_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "channels").mkdir()
            a = [cand(programme_key=f"k{i}", name=f"TEST {i}", owner=f"Org {i}", url=f"https://example.com/{i}")
                 for i in range(10)]
            twin = cand(programme_key="k3 other", name="TEST 3", owner="Org 3", url="https://example.com/3")
            (d / "channels" / "C2.json").write_text(json.dumps({"candidates": a}), encoding="utf-8")
            (d / "channels" / "C5.json").write_text(json.dumps({"candidates": [twin]}), encoding="utf-8")
            code, out, _ = quiet(scout.main, ["split-batches", "--run-dir", tmp, "--size", "4"])
            self.assertEqual(code or 0, 0)
            batches = [read_json(p)["candidates"] for p in sorted((d / "batches").glob("batch-*.json"))]
            self.assertEqual(sum(map(len, batches)), 11)
            self.assertTrue(any(sum(c["name"] == "TEST 3" for c in b) == 2 for b in batches), "twins stay together")
            for k, b in enumerate(batches, 1):
                (d / f"verified-{k}.json").write_text(json.dumps({"candidates": b, "limitations": ["L"]}), encoding="utf-8")
            quiet(scout.main, ["merge-verified", "--run-dir", tmp])
            merged = read_json(d / "verified.json")
            self.assertEqual(len(merged["candidates"]), 11)
            self.assertEqual(merged["limitations"], ["L"])
            self.assertFalse(any("_source_file" in c for c in merged["candidates"]))


class ProductionCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, obj):
        p = self.d / name
        p.write_text(json.dumps(obj), encoding="utf-8")
        return str(p)

    def test_research_preview_never_production(self):
        r = self.write("run.json", run(cand()))
        code, out, _ = quiet(scout.main, ["preview", r, "--out", str(self.d / "pv")])
        self.assertEqual(code, 0)
        self.assertIn("PREVIEW ONLY", out)
        self.assertTrue((self.d / "pv" / "email-preview.html").exists())
        self.assertFalse((self.d / "pv" / "manifest.json").exists())

    def test_gate(self):
        r = self.write("run.json", run(cand(), mode="production"))
        with patch.dict(os.environ, {"SCOUT_PRODUCTION_ENABLED": "false"}):
            code, _, err = quiet(scout.main, ["prepare", r, "--fresh", "--out", str(self.d / "p")])
        self.assertEqual(code, 2); self.assertIn("Production is disabled", err)
        r2 = self.write("run2.json", run(cand(), mode="research"))
        with patch.dict(os.environ, {"SCOUT_PRODUCTION_ENABLED": "true"}):
            code, _, err = quiet(scout.main, ["prepare", r2, "--fresh", "--out", str(self.d / "p")])
        self.assertEqual(code, 2)
        blocked = run(cand(), mode="production")
        for row in blocked["coverage"]:
            if row["channel"] == "C3":
                row.update(status="not-worked", note="blocked")
        r3 = self.write("run3.json", blocked)
        with patch.dict(os.environ, {"SCOUT_PRODUCTION_ENABLED": "true"}):
            code, _, err = quiet(scout.main, ["prepare", r3, "--fresh", "--out", str(self.d / "p")])
        self.assertEqual(code, 2); self.assertIn("C3", err)

    def test_full_cycle_idempotent_and_carry_over(self):
        env = {"SCOUT_PRODUCTION_ENABLED": "true"}
        r = self.write("run.json", run(cand(), mode="production"))
        out = self.d / "p1"
        with patch.dict(os.environ, env):
            self.assertEqual(quiet(scout.main, ["prepare", r, "--fresh", "--out", str(out)])[0], 0)
        manifest = read_json(out / "manifest.json")
        folders = {u["folder"] for u in manifest["uploads"].values()}
        self.assertNotIn(MASTER_ID, folders)
        self.assertTrue(all(u["file_ref"].startswith("sha256:") for u in manifest["uploads"].values()))
        sending = manifest["uploads"]["state_sending"]["path"]
        # A second prepare from the 'sending' state is refused (no duplicate email).
        with patch.dict(os.environ, env):
            code, _, err = quiet(scout.main, ["prepare", r, "--state", sending, "--out", str(self.d / "p2")])
        self.assertEqual(code, 2); self.assertIn("sending", err)
        self.assertEqual(quiet(scout.main, ["finalize", "--out", str(out), "--tracker-link", "https://drive/t?a=1&b=2",
                                             "--records-link", "https://drive/r"])[0], 0)
        html = (out / "email.html").read_text(encoding="utf-8")
        self.assertIn("https://drive/t?a=1&amp;b=2", html)
        self.assertNotIn("{{", html)
        # Delivery fails -> next run (another day) carries the undelivered entry.
        self.assertEqual(quiet(scout.main, ["mark-failed", "--out", str(out), "--error", "SMTP 500"])[0], 0)
        failed = read_json(out / "manifest.json")["uploads"]["state_final"]["path"]
        s = read_json(failed)
        self.assertEqual(s["runs"][TODAY.isoformat()]["status"], "email_failed")
        tomorrow = (TODAY + dt.timedelta(days=1)).isoformat()
        with patch.dict(os.environ, env), patch.object(scout, "today_ist", lambda: TODAY + dt.timedelta(days=1)):
            r2 = self.write("run_next.json", run(cand(name="Other", programme_key="other", url="https://o.example/"),
                                                  mode="production", run_id=tomorrow))
            self.assertEqual(quiet(scout.main, ["prepare", r2, "--state", failed, "--out", str(self.d / "p3")])[0], 0)
        m3 = read_json(self.d / "p3" / "manifest.json")
        self.assertEqual(len(m3["carried_keys"]), 1)
        self.assertEqual(len(m3["digest_keys"]), 2)
        self.assertIn("(T1: 2, T2: 0)", m3["subject"])
        self.assertEqual(quiet(scout.main, ["mark-sent", "--out", str(self.d / "p3"), "--message-id", "m1"])[0], 0)
        final = read_json(read_json(self.d / "p3" / "manifest.json")["uploads"]["state_final"]["path"])
        self.assertTrue(all(e["delivered"] for e in final["entries"].values()))
        # Same-day re-run after success is refused.
        with patch.dict(os.environ, env), patch.object(scout, "today_ist", lambda: TODAY + dt.timedelta(days=1)):
            code, _, err = quiet(scout.main, ["prepare", r2, "--state",
                                              read_json(self.d / "p3" / "manifest.json")["uploads"]["state_final"]["path"],
                                              "--out", str(self.d / "p4")])
        self.assertEqual(code, 2); self.assertIn("already has status 'sent'", err)

    def test_reconcile_and_latest_state(self):
        env = {"SCOUT_PRODUCTION_ENABLED": "true"}
        r = self.write("run.json", run(cand(), mode="production"))
        with patch.dict(os.environ, env):
            quiet(scout.main, ["prepare", r, "--fresh", "--out", str(self.d / "p")])
        sending = read_json(self.d / "p" / "manifest.json")["uploads"]["state_sending"]["path"]
        code, out, _ = quiet(scout.main, ["reconcile", "--state", sending, "--run-id", TODAY.isoformat(),
                                          "--sent-message-id", "abc", "--out", str(self.d / "rc")])
        self.assertEqual(code, 0)
        s = read_json(json.loads(out)["upload"]["path"])
        self.assertEqual(s["runs"][TODAY.isoformat()]["status"], "sent")
        listing = self.write("l.json", {"files": [
            {"id": "1", "title": "scout-state-2026-12-14-033000-sent.json.gz", "createdTime": "2026-12-14T03:40:00Z"},
            {"id": "2", "title": "scout-state-2026-12-17-033000-sent.json.gz", "createdTime": "2026-12-17T03:40:00Z"},
            {"id": "3", "title": "notes.txt", "createdTime": "2026-12-18T03:40:00Z"}]})
        code, out, _ = quiet(scout.main, ["latest-state", "--listing", listing])
        self.assertEqual(json.loads(out)["latest"]["id"], "2")


class Repository(unittest.TestCase):
    def test_no_secrets_or_private_data_committed(self):
        gi = (ROOT / ".gitignore").read_text()
        for pattern in ("scratch/", ".env", "*.xlsx"):
            self.assertIn(pattern, gi)
        self.assertNotEqual(CONFIG["scout_folder_id"], MASTER_ID)

    def test_agents_and_skill_exist(self):
        agents = {p.stem for p in (ROOT / ".claude" / "agents").glob("*.md")}
        self.assertEqual(agents, {"c1-inbox", "c2-platforms", "c3-signals", "c4-programme-owners",
                                  "c5-global-search", "c6-calendar", "verification-agent"})
        self.assertTrue((ROOT / ".claude" / "skills" / "viact-opportunity-scout" / "SKILL.md").exists())

    def test_reference_preserved_in_knowledge_base(self):
        ref = re.sub(r"\s+", " ", (ROOT / "Opportunity_Scout_Reference.md").read_text())
        for name in ("company-profile", "master-sheet", "reference-programmes", "c1-inbox", "c2-platforms",
                     "c3-signals", "c4-programme-owners", "c5-global-search", "c6-calendar", "mission",
                     "eligibility-and-scoring"):
            body = re.sub(r"\s+", " ", (ROOT / "knowledge-base" / f"{name}.md").read_text())
            verbatim = body.split("<!-- verbatim -->")[1] if "<!-- verbatim -->" in body else body
            self.assertIn(verbatim.strip().replace("\\", ""), ref.replace("\\", ""), name)

    def test_settings_deny_master_writes(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
        deny = settings["permissions"]["deny"]
        for tool in ("mcp__Google_Sheets__append_values", "mcp__Google_Sheets__update_spreadsheet",
                     "mcp__Google_Sheets__batch_clear_values", "mcp__Google_Drive__share_file", "mcp__Gmail__forward"):
            self.assertIn(tool, deny)
        for tool in ("mcp__Google-Sheets__append_values", "mcp__Google-Sheets__update_spreadsheet",
                     "mcp__Google-Drive__share_file", "mcp__Google-Drive__update_file"):
            self.assertIn(tool, deny)                                # scheduled sessions use hyphenated names
        hooks = settings["hooks"]["PreToolUse"]
        matchers = [grp["matcher"] for grp in hooks
                    if any("guard_sheets_write.py" in h["command"] for h in grp["hooks"])]
        for name in ("mcp__Google_Sheets__update_values", "mcp__Google-Sheets__update_values"):
            self.assertTrue(any(re.fullmatch(m, name) for m in matchers), name)

    def test_sheets_guard_hook_allows_only_the_tracker(self):
        import subprocess
        hook = ROOT / ".claude" / "hooks" / "guard_sheets_write.py"
        cfg = json.loads((ROOT / "config" / "drive.json").read_text())
        master, tracker = cfg["master_sheet_id"], cfg["tracker_sheet_id"]
        self.assertTrue(tracker and tracker != master)

        def run_hook(tool, sid):
            call = json.dumps({"tool_name": tool, "tool_input": {"spreadsheetId": sid}})
            return subprocess.run([sys.executable, str(hook)], input=call, text=True, capture_output=True).returncode

        self.assertEqual(run_hook("mcp__Google_Sheets__update_values", master), 2)
        self.assertEqual(run_hook("mcp__Google_Sheets__update_values", tracker), 0)
        self.assertEqual(run_hook("mcp__Google_Sheets__update_spreadsheet", tracker), 2)
        self.assertEqual(run_hook("mcp__Google_Sheets__append_values", tracker), 2)
        self.assertEqual(run_hook("mcp__Google_Sheets__get_values", master), 0)
        # Scheduled sessions name the connector "Google-Sheets": the guard must still hold.
        self.assertEqual(run_hook("mcp__Google-Sheets__update_values", master), 2)
        self.assertEqual(run_hook("mcp__Google-Sheets__batch_clear_values", tracker), 2)
        self.assertEqual(run_hook("mcp__Google-Sheets__update_values", tracker), 0)
        self.assertEqual(run_hook("mcp__Google-Sheets__get_values", master), 0)

    def test_applied_match_ignores_years_and_honours_pinned_row(self):
        from scout_engine import applied as ap
        ctx = ap.extract([["Name", "Events URL", "Relevence", "Assigned", "Deadline", "Status"],
                          ["Malaysia Technology Excellence Awards", "https://example-media.com/event/mtea", "", "D", "", "Done"],
                          ["Startup Challange Application Form", "https://corp.example.com/en/startup-challange-form", "", "S", "", "Done"]],
                         "2026-12-31")
        c = {"name": "Malaysia Technology Excellence Awards 2027", "url": "https://form.jotform.com/1"}
        self.assertEqual(ap.match(c, ctx)["row"], 2)
        c = {"name": "Corp Inowhatif Startup Challenge", "url": "https://corp.example.com/en/startup-challenge"}
        self.assertIsNone(ap.match(c, ctx))
        c["team_sheet_row"] = 3
        self.assertEqual(ap.match(c, ctx)["row"], 3)

    def test_platform_home_page_alone_is_not_the_same_opening(self):
        from scout_engine import applied as ap
        ctx = ap.extract([["Name", "Events URL", "Relevence", "Assigned", "Deadline", "Status"],
                          ["OSK Construction", "https://big.example.com/", "", "S", "", "Done"]], "2026-12-31")
        self.assertIsNone(ap.match({"name": "BIG 2.0 - Telekom problem statement", "url": "https://big.example.com/"}, ctx))
        self.assertEqual(ap.match({"name": "BIG 2.0 - OSK construction safety", "url": "https://big.example.com/"}, ctx)["row"], 2)

    def test_annual_watch_and_applied_slices(self):
        import datetime as dt
        from scout_engine import applied as ap
        ctx = ap.extract([["Name", "Events URL", "Relevence", "Assigned", "Deadline", "Status"],
                          ["Alpha Awards", "https://alpha.example/awards", "", "D", "15 January 2026", "Done"],
                          ["Beta Prize", "https://beta.example/", "", "D", "30 November 2026", "Done"],
                          ["Gamma Awards", "https://gamma.example/", "", "D", "1 March 2027", "Done"],
                          ["Paid Awards", "https://paid.example/", "", "", "10 January 2026", "Paid"]], "2026-12-31")
        windows = ap.remember_windows({}, ctx, "2026-12-31")
        self.assertEqual(windows["alpha awards"]["last_deadline"], "2026-01-15")
        watch = ap.annual_watch(windows, None, dt.date(2026, 12, 31))
        self.assertEqual([w["name"] for w in watch], ["Alpha Awards"])      # next Jan 2027; Beta is far, Gamma open
        self.assertEqual(watch[0]["expected_next_deadline"], "2027-01-15")
        parts = ap.slices(ctx, 2)
        self.assertEqual(sum(len(p) for p in parts), 3)                   # Paid row left out
        self.assertNotIn("Paid Awards", [r["name"] for p in parts for r in p])

    def test_d16_calibration_documented_everywhere(self):
        decisions = (ROOT / "knowledge-base" / "team-decisions.md").read_text()
        self.assertIn("| D16 |", decisions)
        self.assertIn("| D17 |", decisions)
        for d in ("D18", "D19", "D20", "D21", "D22"):
            self.assertIn(f"| {d} |", decisions)
        self.assertTrue((ROOT / "knowledge-base" / "team-owners.md").exists())
        self.assertTrue((ROOT / "knowledge-base" / "team-applications.md").exists())
        for agent in ("verification-agent", "c1-inbox", "c2-platforms", "c3-signals", "c4-programme-owners",
                      "c5-global-search", "c6-calendar"):
            text = (ROOT / ".claude" / "agents" / f"{agent}.md").read_text()
            self.assertIn("D16", text, agent)
            self.assertIn("D17", text, agent)
        self.assertIn("C6-d", (ROOT / ".claude" / "skills" / "viact-opportunity-scout" / "SKILL.md").read_text())


if __name__ == "__main__":
    unittest.main()


class Tenders(unittest.TestCase):
    """D14: tenders, procurement notices and government I&T wishes are never opportunities."""

    def test_tender_patterns_classify_tier3(self):
        wish = cand(name="EMSD E&M InnoPortal I&T Wish W-0629: Intelligent Drone Inspection System for Lift",
                    type="Government I&T Wish (solution call)", programme_key="emsd innoportal w-0629")
        c = model.classify(wish)
        self.assertEqual((c["tier"], c["reason_code"]), (3, "TENDER"))
        self.assertIn("D14", c["reason"])
        self.assertEqual(model.classify(cand(type="Public tender for CCTV analytics"))["reason_code"], "TENDER")
        self.assertEqual(model.classify(cand(name="RFP: AI video analytics"))["reason_code"], "TENDER")
        self.assertEqual(model.classify(cand(kind="tender"))["reason_code"], "TENDER")
        # Programmes that select startups stay in scope, even when they mention procurement.
        for name in ("Tokyo Startup Business Proposal Programme (trial procurement)",
                     "Fukuoka City Startup Public Procurement Support", "Aeroporti di Roma Physical AI Challenge",
                     "SparkLabs KSU Cohort 2", "Construction Innovation Awards 2027", "Call for proposals"):
            self.assertEqual(model.classify(cand(name=name))["tier"], 1, name)

    def test_tender_kind_validates(self):
        model.validate_run(run(cand(kind="tender", type="Tender notice")))

    def test_tracked_tender_is_removed_on_next_run(self):
        s = st.new_state()
        wish = cand(name="Departmental solution request", programme_key="dept wish 7", url="https://example.com/w7")
        st.merge_run(run(wish, run_id="2026-12-21"), s)       # tracked under the old rules
        self.assertEqual(len(s["entries"]), 1)
        key = next(iter(s["entries"]))
        s["entries"][key]["name"] = "Departmental I&T Wish W-0007: solution request"   # rule applies later
        s["entries"][key]["delivered"] = False
        merged = st.merge_run(run(cand(), run_id="2026-12-24"), s)
        self.assertEqual(merged["record"]["retracted_keys"], [key])
        self.assertEqual(merged["record"]["counts"]["retracted"], 1)
        self.assertNotIn(key, s["entries"])
        self.assertEqual(s["rejections"][key]["reason_code"], "TENDER")
        self.assertNotIn(key, st.undelivered_keys(s, []))     # not carried into the digest as "new"
        values = tracker_values(st.tracker_entries(s), "2026-12-24")
        self.assertFalse(any("I&T Wish" in r[0] for r in values))
        new_keys = merged["record"]["new_keys"]
        subject, text, html = digest.render(merged, s, new_keys, [], preview=True)
        self.assertIn("Removed from the tracker", html)
        self.assertIn("REMOVED FROM THE TRACKER", text)
        self.assertIn("W-0007", html)


class TeamSheet(unittest.TestCase):
    """D15: openings the team already applied for (task sheet, Status Done) are never shortlisted."""
    VALUES = [["Name", "Events URL", "Relevence", "Assigned", "Deadline", "Status", "Remarks"],
              ["Example Pilot Alpha", "https://www.example.com/pilot?utm_source=x", "9/10", "BS", "Rolling", "Done", "login: secret"],
              ["Old Award 2026", "https://awards.example.org/2026/enter", "", "Dorothy", "30 November 2026", "Done"],
              ["Pending Thing", "https://pending.example.net/apply", "", "", "15 January 2027"],
              ["Ended Thing", "https://ended.example.net/", "", "", "", "End"]]

    def ctx(self):
        from scout_engine import applied
        return applied.extract(self.VALUES, "2026-12-21", "test")

    def test_extract_is_sanitised(self):
        ctx = self.ctx()
        self.assertEqual(len(ctx["rows"]), 4)
        self.assertEqual(ctx["applied_count"], 2)
        self.assertNotIn("secret", json.dumps(ctx))
        self.assertEqual(ctx["rows"][0]["url_key"], "https://example.com/pilot")

    def test_matching_rules(self):
        from scout_engine import applied
        ctx = self.ctx()
        self.assertEqual(applied.match(cand(url="https://example.com/pilot/"), ctx)["name"], "Example Pilot Alpha")
        # A distinctive name (3+ tokens) contained in the other matches; two generic tokens do not.
        self.assertEqual(applied.match(cand(name="Example Pilot Alpha 2027 edition", url="https://other.com/x"), ctx)["name"], "Example Pilot Alpha")
        self.assertIsNone(applied.match(cand(name="Unrelated Cohort", url="https://elsewhere.com/a"), ctx))
        self.assertIsNone(applied.match(cand(name="Pending 2027", url="https://elsewhere.com/b"), ctx))
        self.assertIsNone(applied.match(cand(name="Different Thing", url="https://example.com/other-page"), ctx))
        self.assertEqual(applied.parse_deadline("29th Jan 2027"), dt.date(2027, 1, 29))
        self.assertEqual(applied.parse_deadline("January 8, 2027"), dt.date(2027, 1, 8))
        self.assertEqual(applied.parse_deadline("31/12/2026"), dt.date(2026, 12, 31))
        self.assertIsNone(applied.parse_deadline("Rolling"))
        self.assertIsNone(applied.parse_deadline("March 2027"))

    def test_applied_candidate_is_tier3_and_not_tracked(self):
        s = st.new_state()
        same = cand(name="Example Pilot Alpha", url="https://example.com/pilot")
        pending = cand(name="Pending Thing", programme_key="pending thing", url="https://pending.example.net/apply")
        merged = st.merge_run(run(same, pending, run_id="2026-12-24"), s, applied=self.ctx())
        by = {c["name"]: c for c in merged["classified"]}
        self.assertEqual((by["Example Pilot Alpha"]["tier"], by["Example Pilot Alpha"]["reason_code"]), (3, "APPLIED"))
        # D22: a sheet row the team has not applied for is still never repeated in the tracker
        self.assertEqual((by["Pending Thing"]["tier"], by["Pending Thing"]["reason_code"]), (3, "ON-SHEET"))
        self.assertIn("Team task sheet row 4", by["Pending Thing"]["reason"])
        self.assertEqual(st.tracker_entries(s), [])
        self.assertEqual(merged["record"]["counts"]["applied"], 1)
        self.assertEqual(merged["record"]["counts"]["on_sheet"], 1)
        self.assertEqual(s["learning"]["applied_sheet"]["applied_count"], 2)
        subject, text, html = digest.render(merged, s, merged["record"]["new_keys"], [], preview=True)
        self.assertIn("already on the team task sheet", html)
        self.assertIn("row 4, status blank", html)
        self.assertIn("SKIPPED — ALREADY ON THE TEAM TASK SHEET", text)

    def test_later_opening_after_passed_deadline_is_new(self):
        s = st.new_state()
        later = cand(name="Old Award 2027", programme_key="old award", edition="2027",
                     url="https://awards.example.org/2027/enter",
                     new_cycle_evidence="2027 entry form live, closes 2027-03-01")
        rolling_again = cand(name="Example Pilot Alpha", url="https://example.com/pilot",
                             new_cycle_evidence="form still live")      # rolling row: same opening
        merged = st.merge_run(run(later, rolling_again, run_id="2026-12-24"), s, applied=self.ctx())
        by = {c["name"]: c for c in merged["classified"]}
        # D22: a later edition of an applied row stays off the tracker but is flagged as new
        self.assertEqual((by["Old Award 2027"]["tier"], by["Old Award 2027"]["reason_code"]), (3, "ON-SHEET"))
        self.assertTrue(by["Old Award 2027"]["new_edition"])
        self.assertEqual(by["Example Pilot Alpha"]["reason_code"], "APPLIED")

    def test_unapplied_sheet_row_is_removed_from_tracker(self):
        s = st.new_state()
        st.merge_run(run(cand(name="Pending Thing", programme_key="pending thing",
                              url="https://pending.example.net/apply"), run_id="2026-12-21"), s)
        merged = st.merge_run(run(cand(name="Other", programme_key="other", url="https://o.example/x"),
                                  run_id="2026-12-24"), s, applied=self.ctx())
        key = merged["record"]["retracted_keys"][0]
        self.assertEqual(s["rejections"][key]["reason_code"], "ON-SHEET")
        self.assertEqual([e["name"] for e in st.tracker_entries(s)], ["Other"])

    def test_sheet_match_sticks_to_a_renamed_sighting(self):
        s = st.new_state()
        first = cand(name="Pending Thing", programme_key="pending thing", url="https://pending.example.net/apply")
        st.merge_run(run(first, run_id="2026-12-21"), s, applied=self.ctx())
        renamed = cand(name="Pending Thing Programme 2027", programme_key="pending thing",
                       url="https://other-host.example.org/call")       # matcher alone would miss it
        self.assertIsNone(__import__("scout_engine.applied", fromlist=["match"]).match(renamed, self.ctx()))
        merged = st.merge_run(run(renamed, run_id="2026-12-24"), s, applied=self.ctx())
        self.assertEqual(merged["classified"][0]["reason_code"], "ON-SHEET")
        self.assertEqual(st.tracker_entries(s), [])

    def test_listing_page_does_not_match_a_specific_call_below_it(self):
        from scout_engine import applied
        ctx = {"rows": [{"row": 7, "name": "Enel Grids - Next-Gen Aerial Inspection for Grid Asset Health",
                         "url": "", "url_key": "https://openinnovability.enel.com/challenges/call/2026/9/aerial",
                         "status": "", "applied": False, "deadline": "", "assigned": ""}]}
        listing = cand(name="Enel Open Innovability - Propose a New Project",
                       url="https://openinnovability.enel.com/challenges")
        self.assertIsNone(applied.match(listing, ctx))
        sub = cand(name="Aerial call", url="https://openinnovability.enel.com/challenges/call/2026/9/aerial/apply")
        self.assertEqual(applied.match(sub, ctx)["row"], 7)

    def test_tracked_row_applied_later_is_removed(self):
        s = st.new_state()
        st.merge_run(run(cand(name="Example Pilot Alpha", url="https://example.com/pilot"), run_id="2026-12-21"), s)
        self.assertEqual(len(s["entries"]), 1)
        merged = st.merge_run(run(cand(name="Other", programme_key="other", url="https://o.example/x"),
                                  run_id="2026-12-24"), s, applied=self.ctx())
        self.assertEqual(len(merged["record"]["retracted_keys"]), 1)
        self.assertEqual([e["name"] for e in st.tracker_entries(s)], ["Other"])
        key = merged["record"]["retracted_keys"][0]
        self.assertEqual(s["rejections"][key]["reason_code"], "APPLIED")

    def test_cli_applied_extract_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            vals = Path(d) / "values.json"
            vals.write_text(json.dumps({"values": self.VALUES}), encoding="utf-8")
            code, out, _ = quiet(scout.main, ["applied-extract", str(vals), "--out", f"{d}/ctx.json"])
            self.assertEqual(code, 0, out)
            code, out, _ = quiet(scout.main, ["history-summary", "--applied", f"{d}/ctx.json", "--out", f"{d}/h.json"])
            self.assertEqual(code, 0, out)
            h = read_json(f"{d}/h.json")
            self.assertEqual(sum(r["applied"] for r in h["applied"]), 2)
            self.assertNotIn("secret", json.dumps(h))

    def test_sheets_guard_allows_reading_the_team_sheet(self):
        import subprocess
        hook = Path(scout.__file__).resolve().parents[1] / ".claude" / "hooks" / "guard_sheets_write.py"
        call = {"tool_name": "mcp__Google_Sheets__get_values",
                "tool_input": {"spreadsheetId": CONFIG["applied_sheet_id"], "range": CONFIG["applied_sheet_range"]}}
        self.assertEqual(subprocess.run([sys.executable, str(hook)], input=json.dumps(call), text=True,
                                        capture_output=True).returncode, 0)
        call["tool_name"] = "mcp__Google_Sheets__update_values"
        self.assertEqual(subprocess.run([sys.executable, str(hook)], input=json.dumps(call), text=True,
                                        capture_output=True).returncode, 2)
