from datetime import datetime

import pandas as pd
import streamlit as st

from aidmatch import audit
from aidmatch.monitor import DB, ROOT, connect

LEVEL = {"problem": "Problem", "review": "Check by hand", "note": "Note"}
STATUS = {"ok": "Working", "moved": "Moved", "broken": "Broken", "blocked": "Blocks checks",
          "unreadable": "Works, text not readable", "no_answer": "No answer", "invalid": "Bad address"}

st.set_page_config(page_title="AidMatch Verify", layout="wide")


def monitor_page():
    st.title("Is public benefits information up to date?")
    st.write("AidMatch Verify reads official Pennsylvania, Philadelphia and federal pages and flags "
             "broken links, expired dates and income limits that don't match the current rules.")
    if not DB.exists():
        st.info("No checks yet. Run `python -m aidmatch.monitor` first.")
        return
    con = connect()
    run = con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    if not run:
        st.info("No checks yet. Run `python -m aidmatch.monitor` first.")
        return
    checks = pd.read_sql("""SELECT p.name, p.category, p.level, p.agency, p.info_url, c.status
        FROM checks c JOIN programs p ON p.id=c.program_id WHERE run_id=? ORDER BY p.category, p.name""", con, params=(run["id"],))
    found = pd.read_sql("""SELECT f.severity, p.name, p.agency, f.message, f.evidence, p.info_url
        FROM findings f JOIN programs p ON p.id=f.program_id WHERE run_id=?
        ORDER BY CASE severity WHEN 'problem' THEN 0 WHEN 'review' THEN 1 ELSE 2 END, p.name""", con, params=(run["id"],))
    a, b, c = st.columns(3)
    a.metric("Program pages checked", len(checks))
    b.metric("Pages with a problem", found[found.severity == "problem"].name.nunique())
    c.metric("Last checked", f"{datetime.fromisoformat(run['started_at']).astimezone():%b %-d, %Y}")
    st.subheader("What needs attention")
    if found.empty:
        st.success("Nothing found in the last check.")
    for (name, url), group in found.groupby(["name", "info_url"], sort=False):
        with st.container(border=True):
            st.markdown(f"**{name}** · {group.agency.iloc[0]}")
            for f in group.itertuples():
                st.markdown(f"{LEVEL[f.severity]}: {f.message}")
                if f.evidence and f.evidence != url:
                    st.caption(f.evidence.replace("$", "\\$"))
            st.markdown(f"[Open the official page]({url})")
    st.subheader("All programs")
    checks["status"] = checks.status.map(STATUS)
    st.dataframe(checks, hide_index=True, width="stretch", column_config={
        "name": "Program", "category": "Type", "level": "Level", "agency": "Agency", "status": "Link",
        "info_url": st.column_config.LinkColumn("Official page", display_text="Open")})
    st.caption("A page that passes can still be wrong. Only the agency can say whether someone qualifies.")


def list_page():
    st.title("Check your resource list")
    st.write("Upload a CSV with a program name column and a website column. Phone, deadline, last updated and "
             "notes columns are checked too, if you have them. Don't upload anything about clients.")
    sample = (ROOT / "data" / "sample_list.csv").read_bytes()
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    up = left.file_uploader("Resource list (CSV)", type="csv")
    if right.button("Try the sample list", width="stretch"):
        st.session_state.sample = True
    if up:
        st.session_state.sample = False
    data = up.getvalue() if up else sample if st.session_state.get("sample") else None
    if data is None:
        return
    if st.session_state.get("audited") != hash(data):
        try:
            table = audit.read_csv(data)
            with st.spinner(f"Checking {len(table)} listings…"):
                st.session_state.result = (audit.audit(table), len(table))
            st.session_state.audited = hash(data)
        except Exception as e:
            st.error(f"This list could not be checked. {e}")
            return
    issues, n = st.session_state.result
    if not up:
        st.info("This is a made-up sample with mistakes planted in it. The links are real.")
    a, b, c = st.columns(3)
    a.metric("Listings", n)
    b.metric("Listings to fix", issues[issues.level == "Fix"].row.nunique())
    c.metric("Listings to check by hand", issues[issues.level == "Check by hand"].row.nunique())
    if issues.empty:
        st.success("Nothing to fix.")
        return
    st.dataframe(issues, hide_index=True, width="stretch", column_config={
        "row": "Row", "program": "Program", "level": "Action", "issue": "Issue", "detail": "What we found", "suggestion": "Suggestion"})
    x, y, _ = st.columns([1, 1, 2])
    x.download_button("Download report", audit.html_report(issues, n), "resource-list-report.html", "text/html", width="stretch")
    y.download_button("Download as CSV", audit.safe_csv(issues), "resource-list-issues.csv", "text/csv", width="stretch")


st.navigation([st.Page(list_page, title="Check your list", default=True), st.Page(monitor_page, title="Official pages", url_path="monitor")], position="top").run()
