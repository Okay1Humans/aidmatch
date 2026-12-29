import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd
import pytest

from aidmatch import audit, monitor, rules
from aidmatch.fetch import Page, fetch, is_public

TODAY = date(2026, 12, 28)
BODY = "This program helps families in Pennsylvania pay for basic needs every month. " * 6
G26 = {n: 15960 + 5680 * (n - 1) for n in range(1, 9)}
G25 = {n: 15650 + 5500 * (n - 1) for n in range(1, 9)}
PAGES = {
    "/ok": (200, BODY), "/gone": (404, "nope"), "/refuse": (403, "no"), "/down": (500, "x"),
    "/soft": (200, "<title>Page not found</title>" + BODY), "/js": (200, "Loading..."), "/": (200, BODY),
    "/old": ("/ok", ""), "/tohome": ("/", ""), "/loop": ("/loop", ""),
    "/expired": (200, BODY + "Effective from July 1, 2025 – June 30, 2026"),
}


@pytest.fixture(scope="module")
def site():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            code, body = PAGES[self.path]
            if isinstance(code, str):
                self.send_response(301); self.send_header("Location", code); self.end_headers(); return
            self.send_response(code); self.send_header("Content-Type", "text/html"); self.end_headers()
            self.wfile.write(body.encode())
        def log_message(self, *a): pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.mark.parametrize("path,status", [
    ("/ok", "ok"), ("/gone", "broken"), ("/refuse", "blocked"), ("/down", "no_answer"), ("/soft", "broken"),
    ("/js", "unreadable"), ("/old", "moved"), ("/tohome", "broken"), ("/loop", "broken"), ("/expired", "ok")])
def test_page_status(site, path, status):
    assert fetch(site + path, allow_private=True).status == status


def test_private_addresses_are_refused(site):
    assert fetch(site + "/ok").status == "invalid"
    for u in ("http://localhost/", "http://10.0.0.1/", "http://169.254.169.254/latest", "file:///etc/passwd"):
        assert not is_public(u)


def test_dates():
    assert rules.expired_window("July 1, 2025 – June 30, 2026", TODAY)[1] == date(2026, 6, 30)
    assert not rules.expired_window("November 2, 2026 through April 23, 2027", TODAY)
    assert not rules.expired_window("July 1, 2025 - June 30, 2026 and July 1, 2026 - June 30, 2027", TODAY)
    assert rules.expired_deadline("Applications due by September 30, 2026", TODAY)
    assert not rules.expired_deadline("Applications due by September 30, 2027", TODAY)


def test_limits_match_published_formula():
    snap = dict(enumerate([2660, 3608, 4554, 5500, 6448, 7394, 8340, 9288], 1))
    assert rules.limit_mismatches("snap", snap, G26) == []
    snap[3] = 4454
    assert rules.limit_mismatches("snap", snap, G26) == [(3, 4454, 4554.0)]


def test_wic_switches_in_july_not_january():
    text = BODY + "Monthly Annual " + " ".join(
        f"{n} $1,000 ${rules.LIMITS['wic'][2](g):,}" for n, g in G25.items()) + " For each additional"
    kinds = lambda day: [f[1] for f in monitor.page_findings("wic", Page("ok", 200, "", text), None, {2025: G25, 2026: G26}, day)]
    assert kinds(date(2026, 3, 1)) == []
    assert kinds(date(2026, 7, 1)) == ["income limits differ"]


def test_change_detection():
    assert rules.compare_text("Limit is $100", "Limit is $120")[0] == "important"
    assert rules.compare_text("Call us today", "Call us now")[0] == "wording"
    assert rules.compare_text("same", "same")[0] is None


def test_duplicates():
    d = audit.is_duplicate
    assert d(("SNAP (food stamps)", "a.gov/x"), ("Supplemental Nutrition Assistance (SNAP)", "https://a.gov/x/"))
    assert not d(("LIHEAP cash grant", "https://compass.gov/a"), ("Medicaid", "https://compass.gov/a"))
    assert not d(("Food Pantry District 1", ""), ("Food Pantry District 2", ""))


def test_audit_finds_planted_errors_and_nothing_else():
    pages = {"g": Page("ok", 200, "g", BODY), "b": Page("broken", 404, "b"), "h": Page("ok", 200, "h", BODY)}
    df = pd.DataFrame({"Program": ["Food Help", "Heat Help", "Rent Help"], "Link": ["g", "b", "h"],
                       "Phone": ["1-800-WIC-WINS", "215-555-0100 ext 4", "555-01"], "Due date": ["", "2026-01-01", "2027-01-01"]})
    got = {(r.row, r.issue) for r in audit.audit(df, TODAY, pages.get).itertuples()}
    assert got == {(3, "Broken link"), (3, "Deadline has passed"), (4, "Phone number looks wrong")}


def test_exports_are_safe():
    df = pd.DataFrame([{"row": 2, "program": "<script>x</script>", "level": "Fix", "issue": "a", "detail": "=1+1", "suggestion": ""}])
    assert "'=1+1" in audit.safe_csv(df)
    assert "<script>" not in audit.html_report(df, 1)


def test_monitor_stores_runs_and_reports_changes(tmp_path):
    con = monitor.connect(tmp_path / "t.db")
    monitor.run(con, TODAY, lambda u: Page("ok", 200, u, BODY + "Up to $100"))
    rid = monitor.run(con, TODAY, lambda u: Page("ok", 200, u, BODY + "Up to $120"))
    n = con.execute("SELECT COUNT(*) FROM findings WHERE run_id=? AND kind='important change'", (rid,)).fetchone()[0]
    assert n == con.execute("SELECT COUNT(*) FROM programs").fetchone()[0]
