import json

import numpy as np
import pandas as pd
import pytest

from aidmatch import on_file
from aidmatch.monitor import ROOT

T = pd.read_csv(ROOT / "data/on_file/states.csv").set_index("state")
S = json.loads((ROOT / "data/on_file/summary.json").read_text())
PAGE = "".join(p.read_text() for p in sorted((ROOT / "site").glob("*.html")))


def test_minimum_holds_for_any_overlap():
    """Whatever share of WIC children also have Medicaid or SNAP, the true number left over is never below the minimum."""
    for listed, wic in ((276, 139), (100, 140), (50, 50)):
        for both in range(0, min(listed, wic) + 1):
            assert listed - both >= max(listed - wic, 0)


def test_states_are_complete_and_possible():
    assert len(T) == 51 and T.notna().all().all()
    assert (T.on_file <= T.eligible).all() and (T.at_least <= T.missing).all() and (T.at_least >= 0).all()


def test_minimum_is_below_usdas_direct_estimate():
    assert S["us"]["at_least"] < S["us"]["usda_not_in_wic"] and S["us"]["floor_rate"] < S["us"]["usda_rate"]


def test_survey_does_not_exceed_official_medicaid_count():
    assert S["pa"]["official_at_least"] > S["pa"]["at_least"] > S["pa"]["worst_case"] > 100_000


def test_outreach_list_matches_the_survey_total():
    assert len(on_file.OUTREACH) == len(set(on_file.OUTREACH)) == 27       # the report's own count
    assert not set(on_file.OUTREACH) & set(on_file.NO_ANSWER)


def test_trial_size_against_a_standard_formula():
    from statsmodels.stats.power import NormalIndPower
    from statsmodels.stats.proportion import proportion_effectsize
    other = NormalIndPower().solve_power(proportion_effectsize(.08, .07), alpha=.05, power=.8)
    assert on_file.families_needed(.07, .01) == pytest.approx(other, rel=.005)
    assert S["trial"]["power"] == pytest.approx(.8, abs=.01) and S["trial"]["false_alarms"] == pytest.approx(.05, abs=.005)


def test_report_quotes_the_results():
    pa, us, o, x = S["pa"], S["us"], S["outreach"], S["texting"]
    for text in (f"At least {round(pa['at_least'], -3):,.0f} of them", f"About {round(pa['on_file'], -3):,.0f} young children", f"{round(pa['low'], -3):,.0f} to {round(pa['high'], -3):,.0f}",
                 f"at least {us['at_least'] / 1e6:.1f} million", f"is {us['usda_not_in_wic'] / 1e6:.1f} million",
                 f"The {o['with']} that do", f"enroll {o['rate_with']:.0%}", f"the {o['without']} that don't enroll {o['rate_without']:.0%}",
                 f"about {round(x['virginia'], -2):,.0f} to {round(x['massachusetts'], -2):,.0f}"):
        assert text in PAGE, text
    assert o["low"] < 0 < o["high"]                                      # "could be chance"
