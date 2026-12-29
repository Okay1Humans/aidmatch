"""Check every monitored program, store the result, and record what needs a person's attention."""
import csv, hashlib, sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

from . import rules
from .fetch import fetch

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "aidmatch.db"
GUIDELINE_URL = "https://aspe.hhs.gov/topics/poverty-economic-mobility/poverty-guidelines"
STATUS_SEVERITY = {"broken": "problem", "invalid": "problem", "moved": "review",
                   "blocked": "note", "no_answer": "review", "unreadable": "note"}


def connect(path=DB):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript((Path(__file__).parent / "schema.sql").read_text())
    return con


def load_programs(con, path=ROOT / "data" / "programs.csv"):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    con.executemany("""INSERT INTO programs VALUES(:id,:name,:category,:level,:agency,:info_url)
        ON CONFLICT(id) DO UPDATE SET name=excluded.name, category=excluded.category, level=excluded.level,
        agency=excluded.agency, info_url=excluded.info_url""", rows)
    return rows


def load_guidelines(path=ROOT / "data" / "poverty_guidelines.csv"):
    """{year: {household size: dollars}} saved from earlier runs."""
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out.setdefault(int(r["year"]), {})[int(r["household_size"])] = float(r["amount"])
    return out


def save_guidelines(guidelines, path=ROOT / "data" / "poverty_guidelines.csv"):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year", "household_size", "amount"])
        w.writerows((y, n, int(v)) for y in sorted(guidelines) for n, v in sorted(guidelines[y].items()))


def page_findings(pid, page, previous_text, guidelines, today):
    """All findings for one page as (severity, kind, message, evidence)."""
    out = []
    if page.status != "ok":
        out.append((STATUS_SEVERITY[page.status], "link", page.detail, page.final_url))
    if page.status not in ("ok", "moved"):
        return out
    if w := rules.expired_window(page.text, today):
        out.append(("problem" if pid in rules.LIMITS else "review", "expired dates",
                    f"The newest date range on the page ended {w[1]:%B %-d, %Y}.", w[2]))
    if d := rules.expired_deadline(page.text, today):
        out.append(("review", "past deadline", f"The page shows a deadline that passed on {d[0]:%B %-d, %Y}.", d[1]))
    if pid in rules.LIMITS:
        reader, period, _, meaning = rules.LIMITS[pid]
        limits = reader(page.text)
        if len(limits) < 8:
            out.append(("review", "limits not read", "The income table could not be read. The page layout may have changed.", ""))
        elif not (known := [guidelines[y] for y in rules.guideline_years_in_force(pid, today) if y in guidelines]):
            out.append(("review", "limits not checked", "The poverty guideline for the right year is not on file, so limits were not compared.", ""))
        elif all(tries := [rules.limit_mismatches(pid, limits, g) for g in known]):
            bad = tries[0]
            n, shown, expected = bad[0]
            out.append(("problem", "income limits differ",
                        f"{len(bad)} of {len(limits)} income limits do not match {meaning}.",
                        f"Household of {n}: page shows ${shown:,.0f}, current guideline gives ${expected:,.0f} per {period}."))
    if previous_text:
        level, evidence = rules.compare_text(previous_text, page.text)
        if level:
            out.append(("review" if level == "important" else "note", f"{level} change",
                        "A dollar amount, percent or date changed since the last check." if level == "important"
                        else "The wording changed since the last check.", evidence))
    return out


def run(con, today=None, get=fetch):
    today = today or date.today()
    programs = load_programs(con)
    with ThreadPoolExecutor(8) as pool:
        guide_job = pool.submit(get, GUIDELINE_URL)
        pages = list(pool.map(lambda p: get(p["info_url"]), programs))
        guide_text = guide_job.result().text
    guidelines, year = load_guidelines(), rules.guideline_year(guide_text)
    newest = rules.read_poverty_guidelines(guide_text)
    if year and len(newest) == 8 and year not in guidelines:
        guidelines[year] = newest
        save_guidelines(guidelines)
    with con:
        run_id = con.execute("INSERT INTO runs(started_at) VALUES(?)",
                             (datetime.now(timezone.utc).isoformat(timespec="seconds"),)).lastrowid
        con.executemany("INSERT INTO income_limits VALUES(?,?,?,?,?)",
                        [(run_id, "poverty guideline", n, v, "year") for n, v in newest.items()])
        for p, page in zip(programs, pages):
            old = con.execute("""SELECT text FROM checks WHERE program_id=? AND status IN('ok','moved')
                                 ORDER BY run_id DESC LIMIT 1""", (p["id"],)).fetchone()
            con.execute("INSERT INTO checks VALUES(?,?,?,?,?,?,?)", (
                run_id, p["id"], page.status, page.code, page.final_url,
                hashlib.sha256(page.text.encode()).hexdigest() if page.text else None, page.text))
            if p["id"] in rules.LIMITS and page.text:
                reader, period, *_ = rules.LIMITS[p["id"]]
                con.executemany("INSERT INTO income_limits VALUES(?,?,?,?,?)",
                                [(run_id, p["id"], n, v, period) for n, v in reader(page.text).items()])
            con.executemany("INSERT INTO findings(run_id,program_id,severity,kind,message,evidence) VALUES(?,?,?,?,?,?)",
                            [(run_id, p["id"], *f) for f in page_findings(p["id"], page, old and old["text"], guidelines, today)])
    return run_id


if __name__ == "__main__":
    con = connect()
    rid = run(con)
    for s, n in con.execute("SELECT status, COUNT(*) FROM checks WHERE run_id=? GROUP BY 1", (rid,)):
        print(f"{n:3} {s}")
    for r in con.execute("SELECT * FROM findings WHERE run_id=? ORDER BY severity", (rid,)):
        print(f"[{r['severity']}] {r['program_id']}: {r['message']} {r['evidence']}")
