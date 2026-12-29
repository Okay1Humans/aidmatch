"""Build data/warehouse.db from raw Census, USDA, BLS and AidMatch files, and test it."""
import json, math, sqlite3, warnings, zipfile
from datetime import datetime

import numpy as np
import openpyxl
import pandas as pd

from .monitor import ROOT

RAW, DB = ROOT / "data" / "raw", ROOT / "data" / "warehouse.db"
OUT = ROOT / "data" / "cost"
STATES = {"pa": "Pennsylvania", "ct": "Connecticut"}
POVERTY = {2025: (15650, 5500), 2026: (15960, 5680)}
REPS = [f"PWGTP{i}" for i in range(1, 81)]


def inflation():
    """Consumer prices in the latest 2026 months over the 2024 average (BLS, all items)."""
    rows = json.loads((RAW / "bls_cpi.json").read_text())["Results"]["series"][0]["data"]
    v = {(int(r["year"]), r["period"]): float(r["value"]) for r in rows if r["period"] <= "M12" and r["value"] != "-"}
    old = np.mean([x for (y, _), x in v.items() if y == 2024])
    new = [v[k] for k in sorted(k for k in v if k[0] == 2026 and k[1] >= "M07")]
    return float(np.mean(new) / old)


def pums(code):
    def read(kind, cols):
        z = zipfile.ZipFile(RAW / "pums" / f"csv_{kind}{code}.zip")
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        return pd.read_csv(z.open(name), usecols=cols, dtype={"SERIALNO": str})
    h = read("h", ["SERIALNO", "TYPEHUGQ", "NP", "HINCP", "ADJINC", "FS"])
    p = read("p", ["SERIALNO", "AGEP", "HINS4", "PWGTP", *REPS])
    everyone = int(p.PWGTP.sum())
    kids = p[p.AGEP < 5].merge(h[(h.TYPEHUGQ == 1) & (h.NP > 0)], on="SERIALNO")
    assert kids.HINCP.notna().all() and kids.FS.isin([1, 2]).all()
    return kids, everyone


def sheet(path, name):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return list(openpyxl.load_workbook(path, data_only=True)[name].iter_rows(values_only=True))


def wic_tables():
    months, years = [], []
    for fy in (2025, 2026):
        for tab, measure in (("Total Number of Participants", "participants"), ("Average Food Cost Per Person", "food_cost"),
                             ("Total Infants", "infants"), ("Children Participating", "children")):
            rows = sheet(RAW / f"wicagencies{fy}ytd-12.xlsx", tab)
            head = next(r for r in rows if any(isinstance(c, datetime) for c in r))
            for r in rows[rows.index(head) + 1:]:
                if r[0] and isinstance(r[1], (int, float)):
                    months += [(str(r[0]).strip(), d.strftime("%Y-%m"), measure, float(v))
                               for d, v in zip(head, r) if isinstance(d, datetime) and isinstance(v, (int, float))]
    for file, tab, measure in (("26wifypart-12", "Part", "participants"), ("25wifyavgfd-costs-12", "Average", "food_cost")):
        for r in sheet(RAW / f"{file}.xlsx", tab):
            if r[0] and isinstance(r[1], (int, float)):
                years += [(str(r[0]).strip(), 2022 + i, measure, float(v)) for i, v in enumerate(r[1:6]) if isinstance(v, (int, float))]
    return list({k[:3]: k for k in months}.values()), list({k[:3]: k for k in years}.values())


def build():
    OUT.mkdir(exist_ok=True)
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    con.executescript((ROOT / "sql" / "01_schema.sql").read_text())
    growth, totals, next_id = inflation(), {}, 1
    for code, state in STATES.items():
        k, totals[state] = pums(code)
        k["income"] = k.HINCP * k.ADJINC / 1e6
        home = k.drop_duplicates("SERIALNO")
        con.executemany("INSERT INTO household VALUES(?,?,?,?,?,?)", zip(
            home.SERIALNO, [state] * len(home), home.NP.tolist(), home.income.tolist(), (home.income * growth).tolist(), (home.FS == 1).astype(int).tolist()))
        ids = list(range(next_id, next_id + len(k)))
        next_id += len(k)
        con.executemany("INSERT INTO child VALUES(?,?,?,?,?)", zip(ids, k.SERIALNO, k.AGEP.tolist(), (k.HINS4 == 1).astype(int).tolist(), k.PWGTP.tolist()))
        w = k[REPS].to_numpy()
        con.executemany("INSERT INTO child_weight VALUES(?,?,?)", ((c, r + 1, float(w[i, r])) for i, c in enumerate(ids) for r in range(80)))
    con.executemany("INSERT INTO income_limit VALUES(?,?,?)", [(y, n, math.ceil(round(1.85 * (a + b * (n - 1)), 6)))
                                                              for y, (a, b) in POVERTY.items() for n in range(1, 21)])
    months, years = wic_tables()
    con.executemany("INSERT INTO wic_month VALUES(?,?,?,?)", months)
    con.executemany("INSERT INTO wic_year VALUES(?,?,?,?)", years)
    panel = pd.read_csv(ROOT / "data" / "study" / "county_panel.csv", dtype={"fips": str})
    panel[["fips", "county", "year", "snap", "poverty", "poverty_rate", "unemployment"]].to_sql("county_year", con, if_exists="append", index=False)
    pd.read_csv(ROOT / "data" / "snap_state_monthly.csv").to_sql("snap_month", con, if_exists="append", index=False)
    from .link_study import summarize
    d = summarize(draws=10)[1]
    d["group_id"] = d.group.astype("category").cat.codes          # names stay out of the warehouse
    d["is_government"] = d.url.str.contains(r"^https?://[^/]*\.(?:gov|mil)(?:[/:]|$)", regex=True).astype(int)
    d[["group_id", "url", "status", "is_government"]].to_sql("link_check", con, if_exists="append", index=False)
    con.commit()
    return con, {"inflation": growth, "people": totals}


def query(con, name):
    return pd.read_sql((ROOT / "sql" / name).read_text(), con)


def quality(con, facts):
    """Every check states what was compared, both numbers, and the result."""
    one = lambda q: con.execute(q).fetchone()[0]
    rows = []

    def check(name, got, expected, ok, note=""):
        rows.append({"check": name, "found": got, "expected": expected, "passed": bool(ok), "note": note})
    # Published 2024 resident populations (Census Vintage 2024): the weighted microdata must add up to them.
    for state, official in (("Pennsylvania", 13078751), ("Connecticut", 3675069)):
        got = facts["people"][state]
        check(f"{state} microdata adds up to the official population", got, official, abs(got / official - 1) < .001)
    check("Homes with no matching children", one("SELECT COUNT(*) FROM household h LEFT JOIN child c USING(serialno) WHERE c.serialno IS NULL"), 0,
          one("SELECT COUNT(*) FROM household h LEFT JOIN child c USING(serialno) WHERE c.serialno IS NULL") == 0)
    n = one("SELECT COUNT(*) FROM child")
    check("Replicate weights per child", one("SELECT COUNT(*) FROM child_weight"), n * 80, one("SELECT COUNT(*) FROM child_weight") == n * 80)
    check("Counties in every year", one("SELECT MIN(c) FROM (SELECT COUNT(*) c FROM county_year GROUP BY year)"), 67,
          one("SELECT MIN(c) FROM (SELECT COUNT(*) c FROM county_year GROUP BY year)") == 67)
    counties = one("SELECT SUM(snap) FROM county_year WHERE year=2024")
    state = pd.read_csv(RAW / "cntysnap.csv", skiprows=2, dtype=str)
    state = float(state[(state["State FIPS code"] == "42") & (state["County FIPS code"] == "000")]["July 2024"].iloc[0].replace(",", ""))
    check("67 counties add up to the state SNAP total, July 2024", counties, state, abs(counties - state) <= 67, "Rounding of up to one person per county is allowed.")
    rec = query(con, "03_reconcile_wic.sql")
    before, after = int((rec.percent_apart.abs() > .1).sum()), int((rec.percent_apart_after_fix.abs() > .1).sum())
    worst = rec.iloc[0]
    check("WIC yearly and monthly counts that disagree after adding tribal programs", after, 0, after == 0,
          f"{before} of {len(rec)} disagreed at first, the worst being {worst.state} at {worst.percent_apart:.1f}%. USDA's yearly state rows include tribal programs; the monthly ones don't.")
    missing = one("SELECT COUNT(*) FROM income_limit a JOIN income_limit b USING(people) WHERE a.guideline_year=2025 AND b.guideline_year=2026 AND b.yearly<=a.yearly")
    check("Income limits that failed to rise from 2025 to 2026", missing, 0, missing == 0)
    dhs, census = one("SELECT persons FROM snap_month WHERE month='2025-07'"), counties
    check("State count for July 2025 against Census for July 2024", dhs, census, True,
          f"{100 * (dhs / census - 1):+.1f}%. Different years and methods, so kept separate and never averaged.")
    return pd.DataFrame(rows)


if __name__ == "__main__":
    con, facts = build()
    q = quality(con, facts)
    q.to_csv(OUT / "quality.csv", index=False)
    print(facts); print(q.to_string()); print(query(con, "02_gap_estimate.sql").to_string()); print(query(con, "03_reconcile_wic.sql").head(8).to_string())
    print({t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("household", "child", "child_weight", "wic_month", "wic_year", "county_year", "link_check")})
