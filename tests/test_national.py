import json

import pandas as pd
import pytest

from aidmatch import national
from aidmatch.monitor import ROOT

T = pd.read_csv(ROOT / "data/national/states.csv").set_index("state")
S = json.loads((ROOT / "data/national/summary.json").read_text())


def test_every_state_is_there_once():
    assert sorted(T.index) == sorted(national.STATES) and T.notna().all().all()


def test_records_add_up_to_the_country():
    assert S["population"] == pytest.approx(340_110_988, abs=60)      # Census Vintage 2024 total


def test_pennsylvania_matches_the_sql_study():
    r = json.loads((ROOT / "data/cost/results.json").read_text())["states"]["Pennsylvania"]
    assert T.eligible["PA"] == r["counted"]["eligible"]["estimate"]
    assert T.se["PA"] == pytest.approx(r["counted"]["eligible"]["standard_error"], abs=.001)
    assert T.enrolled["PA"] == pytest.approx(r["enrolled"])


def test_tribal_programs_count_once():
    m = pd.DataFrame(national.wic_tables()[0], columns=["state", "month", "measure", "value"])
    tribal = [s for s in m.state.unique() if ", " in s]
    assert T.tribal_programs.sum() == len(tribal)


def test_usda_table_was_read_correctly():
    u = pd.read_csv(ROOT / "data/national/usda_rates.csv").set_index("name")
    assert u.loc["Pennsylvania"].tolist() == [67.5, 36.7, 43.7] and u.loc["Connecticut"].tolist() == [70.1, 42.8, 48.1]


def test_report_quotes_the_summary():
    page = "".join(p.read_text() for p in sorted((ROOT / "site").glob("*.html")))
    for text in (f"{S['missing'] / 1e6:.1f} million eligible", f"{S['people_read'] / 1e6:.1f} million Census records", f"{S['average_miss']:.1f} points on average",
                 f"{S['within_5']} of 51 are within", f"{round(S['extra_children'], -3):,.0f} more children"):
        assert text in page, text
    assert (S["pa_rank"], S["pa_rank_low"], S["pa_rank_high"]) == (4, 2, 12)
