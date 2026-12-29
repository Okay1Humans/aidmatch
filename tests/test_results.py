import pandas as pd
import pytest

from aidmatch import states
from aidmatch.fetch import _key
from aidmatch.link_study import wilson


def test_limits_match_the_published_tables():
    # Read from official state pages: Pennsylvania (2025-26) and Massachusetts (2026-27).
    assert {28953, 39128, 49303, 2413, 3261, 4109} <= states.signatures("PA", 2025)
    assert {29526, 40034, 50542, 61050, 2461, 3337, 4212, 5088} <= states.signatures("MA", 2026)
    assert 70208 in states.signatures("HI", 2026)


def test_years_shown_reads_both_number_styles():
    assert states.years_shown("1 $29,526 2 $40,034 3 $50,542", "PA")[2026] == 3
    assert states.years_shown("28953 39128 49303", "PA") == {2026: 0, 2025: 3, 2024: 0, 2023: 0}
    assert states.years_shown("$29,526", "AK")[2026] == 0


@pytest.mark.parametrize("hits,result", [
    ([{2026: 6, 2025: 0}], "current"), ([{2026: 0, 2025: 6}], "out of date"), ([{2026: 1, 2025: 2}], "not found"),
    ([{2026: 6, 2025: 0}, {2026: 0, 2025: 6}], "mixed"), ([{2026: 6, 2025: 6}], "current"), ([], "not found")])
def test_judge(hits, result):
    assert states.judge([(str(i), h) for i, h in enumerate(hits)])[0] == result


def test_wilson_matches_known_value():
    lo, hi = wilson(26, 28)
    assert round(lo, 3) == 0.774 and round(hi, 3) == 0.980


def test_home_page_link_is_not_called_broken():
    assert _key("https://a.org/index.html")[1] == _key("https://a.org/")[1] == ""
    assert _key("https://a.org/help")[1] == "/help"
