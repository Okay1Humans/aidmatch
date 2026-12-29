"""Check an organization's own resource list (a CSV) and say what to fix."""
import csv, difflib, html, io, re, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd

from . import rules
from .fetch import _key, fetch

ALIASES = {
    "name": ["name", "program", "program name", "resource", "resource name", "title", "organization", "service"],
    "url": ["url", "link", "website", "web site", "site", "web address", "application link", "webpage"],
    "phone": ["phone", "phone number", "telephone", "contact phone"],
    "deadline": ["deadline", "due date", "expires", "expiration", "end date", "closes"],
    "description": ["description", "details", "notes", "summary", "eligibility", "about"],
    "updated": ["last updated", "updated", "last verified", "verified", "last reviewed", "date verified"],
}
SEVERITY = {"problem": "Fix", "review": "Check by hand", "note": "Note"}
MAX_ROWS = 500


def match_columns(columns):
    clean = {re.sub(r"[^a-z]+", " ", str(c).lower()).strip(): c for c in columns}
    return {field: next((clean[a] for a in names if a in clean), None) for field, names in ALIASES.items()}


def read_csv(data):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("This file is not a readable CSV.")


def _words(name):
    name = re.sub(r"\([^)]*\)", " ", name.lower()).replace("&", " and ")
    drop = {"the", "a", "of", "for", "and", "program", "programs", "pa", "pennsylvania"}
    return " ".join(w for w in re.findall(r"[a-z0-9]+", name) if w not in drop)


def _acronyms(name):
    return set(re.findall(r"\b[A-Z]{3,}\b", name))


def is_duplicate(a, b):
    """Same program listed twice? a and b are (name, url)."""
    na, nb = _words(a[0]), _words(b[0])
    if not na or not nb:
        return False
    if na == nb:
        return True
    alike = difflib.SequenceMatcher(None, na, nb).ratio()
    same_link = bool(a[1] and b[1]) and _key(a[1]) == _key(b[1])
    if same_link and (alike >= 0.6 or _acronyms(a[0]) & _acronyms(b[0])):
        return True
    return alike >= 0.93 and re.findall(r"\d+", na) == re.findall(r"\d+", nb)


def _parse_day(s):
    d = pd.to_datetime(s, errors="coerce")
    return None if pd.isna(d) else d.date()


def audit(df, today=None, get=fetch):
    """Returns a table of issues: row, program, level, issue, detail, suggestion."""
    today = today or date.today()
    if len(df) > MAX_ROWS:
        raise ValueError(f"This list has {len(df)} rows. The limit is {MAX_ROWS} at a time.")
    cols = match_columns(df.columns)
    if not cols["name"] or not cols["url"]:
        raise ValueError("The list needs a name column and a website column. Found: " + ", ".join(map(str, df.columns)))
    val = lambda i, f: str(df.iloc[i][cols[f]]).strip() if cols[f] else ""
    issues = []

    def add(i, sev, issue, detail="", suggestion=""):
        issues.append({"row": i + 2, "program": val(i, "name") or "(no name)", "level": SEVERITY[sev],
                       "issue": issue, "detail": detail, "suggestion": suggestion})

    urls = sorted({val(i, "url") for i in range(len(df))} - {""})
    with ThreadPoolExecutor(8) as pool:
        pages = dict(zip(urls, pool.map(get, urls)))
    window = lambda text: rules.expired_window(text, today)
    # Compare where links end up, so an old and a new address of one page still match.
    lands = lambda u: (pages[u].final_url or u) if u else ""

    for i in range(len(df)):
        url = val(i, "url")
        if not val(i, "name"):
            add(i, "problem", "Missing name")
        if not url:
            add(i, "problem", "Missing website", suggestion="Add the official page.")
        else:
            p = pages[url]
            if p.status in ("broken", "invalid"):
                add(i, "problem", "Broken link", p.detail,
                    "Open it in a browser first, because some sites show this error only to automated tools. "
                    "If it is broken, find the current official page.")
            elif p.status == "moved":
                add(i, "review", "Page moved", p.detail, p.final_url)
            elif p.status == "no_answer":
                add(i, "review", "Site did not answer", p.detail, "Try again later before changing it.")
            elif p.status in ("blocked", "unreadable"):
                add(i, "note", "Could not be checked", p.detail)
            if p.status in ("ok", "moved") and (w := window(p.text)):
                add(i, "review", "Page may be out of date", f"The newest date range on the page is over: {w[2]}",
                    "Confirm the current rules with the agency.")
        if s := val(i, "deadline"):
            d = _parse_day(s)
            if d is None:
                add(i, "note", "Deadline not understood", s)
            elif d < today:
                add(i, "problem", "Deadline has passed", s, "Update or remove the date.")
        if (s := val(i, "updated")) and (d := _parse_day(s)) and (today - d).days > 365:
            add(i, "review", "Not reviewed in over a year", s)
        if s := val(i, "phone"):
            digits = len(re.sub(r"[^0-9A-Za-z]", "", re.split(r"(?i)\s*(?:ext|x)\.?\s*\d", s)[0]))
            if digits not in (3, 10, 11):
                add(i, "review", "Phone number looks wrong", s)
        if w := window(val(i, "description")):
            add(i, "review", "Description has old dates", w[2])
        for j in range(i):
            if is_duplicate((val(i, "name"), lands(url)), (val(j, "name"), lands(val(j, "url")))):
                add(i, "review", "Possible duplicate", f"Looks like row {j + 2}: {val(j, 'name')}", "Merge the two listings.")
                break
    order = {v: k for k, v in enumerate(SEVERITY.values())}
    out = pd.DataFrame(issues, columns=["row", "program", "level", "issue", "detail", "suggestion"])
    return out.sort_values(["level", "row"], key=lambda s: s.map(order) if s.name == "level" else s).reset_index(drop=True)


def safe_csv(df):
    """CSV text whose cells can't run as spreadsheet formulas."""
    fix = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v
    return df.map(fix).to_csv(index=False, quoting=csv.QUOTE_MINIMAL)


def html_report(issues, n_rows, title="Resource list check", today=None):
    today = today or date.today()
    e = lambda v: html.escape(str(v))
    clean = n_rows - issues[issues.level != "Note"].row.nunique()
    rows = "".join(f"<tr><td>{r.row}</td><td>{e(r.program)}</td><td>{e(r.level)}</td><td><b>{e(r.issue)}</b><br>{e(r.detail)}</td>"
                   f"<td>{e(r.suggestion)}</td></tr>" for r in issues.itertuples())
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{e(title)}</title><style>body{{font:16px/1.5 system-ui,sans-serif;max-width:960px;margin:40px auto;padding:0 20px;color:#191919}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #ddd;overflow-wrap:anywhere}}
</style><h1>{e(title)}</h1><p>Checked {today:%B %-d, %Y}. {n_rows} listings, {clean} with nothing to fix or check.</p>
<table><thead><tr><th>Row</th><th>Program</th><th>Action</th><th>What we found</th><th>Suggestion</th></tr></thead><tbody>{rows}</tbody></table>
<p>This is an automated check. Confirm anything about eligibility with the agency before changing it.</p></html>"""


if __name__ == "__main__":
    table = read_csv(open(sys.argv[1], "rb").read())
    result = audit(table)
    print(result.to_string(index=False))
