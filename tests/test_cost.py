import json
import sqlite3

import numpy as np
import pandas as pd
import pytest

from aidmatch import cost, warehouse
from aidmatch.monitor import ROOT

needs_data = pytest.mark.skipif(not (warehouse.RAW / "pums" / "csv_ppa.zip").exists(), reason="run aidmatch.get_data first")


@pytest.fixture(scope="module")
def con():
    if not warehouse.DB.exists():
        warehouse.build()
    return sqlite3.connect(warehouse.DB)


def test_survey_error_formula():
    assert cost.survey_se(100, [100] * 80) == 0
    assert cost.survey_se(100, [110] * 80) == pytest.approx(20)


@needs_data
def test_sql_matches_a_separate_pandas_calculation(con):
    kids, _ = warehouse.pums("pa")
    income = kids.HINCP * kids.ADJINC / 1e6 * warehouse.inflation()
    limit = lambda first, extra: np.ceil((1.85 * (first + extra * (kids.NP - 1))).round(6))
    medicaid = kids.HINS4.eq(1).groupby(kids.SERIALNO).transform("any")
    gap = (income > limit(15650, 5500)) & (income <= limit(15960, 5680)) & ~medicaid & kids.FS.ne(1)
    sql = warehouse.query(con, "02_gap_estimate.sql").set_index(["state", "measure"]).loc[("Pennsylvania", "in the gap, not auto-qualified")]
    assert sql.estimate == kids.PWGTP[gap].sum() and sql["sample"] == gap.sum()
    reps = kids.loc[gap, warehouse.REPS].sum()
    assert sql.standard_error == pytest.approx(cost.survey_se(sql.estimate, reps))


@needs_data
def test_tribal_programs_explain_every_mismatch(con):
    r = warehouse.query(con, "03_reconcile_wic.sql")
    assert (r.percent_apart.abs() > .1).sum() == 24 and r.percent_apart_after_fix.abs().max() < .1


def test_ages_add_up_to_the_total():
    r = json.loads((ROOT / "data/cost/results.json").read_text())
    ages = sum(a["eligible"] for a in r["match_national"]["by_age"])
    assert ages == r["states"]["Pennsylvania"]["counted"]["eligible"]["estimate"]


def test_r_and_python_agree():
    r = json.loads((ROOT / "data/cost/results.json").read_text())
    lines = dict(x.split("=") for x in (ROOT / "data/cost/r_check.txt").read_text().splitlines()[1:])
    e = r["county_effect"]
    assert float(lines["effect"]) == pytest.approx(e["effect"], rel=1e-6)
    assert float(lines["clustered_se"]) == pytest.approx((e["high"] - e["low"]) / 2 / 1.959964, rel=1e-4)
    assert float(lines["links_p"]) == pytest.approx(r["links"]["p_ignoring_groups"], rel=1e-6)


def test_report_page_uses_the_saved_results():
    page = "".join(p.read_text() for p in sorted((ROOT / "site").glob("*.html")))
    r = json.loads((ROOT / "data/cost/results.json").read_text())
    kids = r["states"]["Pennsylvania"]["not_enrolled"]["children"]["middle"]
    assert f"{round(kids, -3):,.0f} eligible children" in page
    assert f"{round(r['match_national']['children'], -3):,.0f} children" in page
    assert f"${round(r['match_national']['yearly_value'] / 1e6)} million" in page
