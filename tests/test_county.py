import json

import numpy as np
import pandas as pd
import pytest

from aidmatch import county, forecast
from aidmatch.monitor import ROOT

D = pd.read_csv(ROOT / "data/county/counties.csv", dtype={"fips": str})
E = pd.read_csv(ROOT / "data/county/enrollment.csv")
S = json.loads((ROOT / "data/county/summary.json").read_text())


def simple(d, n, r):
    """The rule the web page uses: the neediest rural counties first, then the neediest of the rest."""
    d = d.sort_values("not_enrolled", ascending=False)
    first = d[d.rural].head(r)
    return pd.concat([first, d.drop(first.index).head(n - len(first))])


@pytest.mark.parametrize("n,r", [(1, 0), (5, 2), (12, 4), (12, 12), (30, 0), (20, 9)])
def test_page_planner_matches_the_integer_program(n, r):
    best = D.not_enrolled[county.choose(D.not_enrolled, D.rural, n, r)].sum()
    assert simple(D, n, r).not_enrolled.sum() == pytest.approx(best)


def test_every_county_and_month_is_present():
    assert E.groupby("month").county.nunique().eq(67).all() and E.month.nunique() == 72
    assert E.filled.sum() == S["filled_rows"] == 128


def test_a_known_page_was_read_correctly():
    m = E[E.month == "2026-11"].set_index("county")
    assert m.people["Philadelphia"] == 35524 and m.people["Allegheny"] == 10083 and m.people.sum() == 172428 - 7
    assert m.kids["Adams"] == 740 + 56 + 173 + 43


def test_counties_add_up_to_the_state():
    r = json.loads((ROOT / "data/cost/results.json").read_text())["states"]["Pennsylvania"]
    assert D.eligible.sum() == pytest.approx(r["counted"]["eligible"]["estimate"], rel=1e-6)
    assert D.enrolled.sum() == pytest.approx(r["enrolled"], rel=.001)
    assert D.rural.sum() == 48                        # the official count of rural counties


def test_forecast_inputs_never_use_the_future():
    w = forecast.load()
    before = forecast.table(w).query("origin == '2025-03'")[forecast.COLS]
    w.loc["2025-04":] *= 3
    after = forecast.table(w).query("origin == '2025-03'")[forecast.COLS]
    assert np.allclose(before, after)
