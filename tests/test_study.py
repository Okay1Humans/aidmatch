import numpy as np
import pandas as pd

from aidmatch import study


def fake(seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame([{"fips": f, "county": f, "year": y, "snap": 1000 * np.exp(rng.normal(0, .1)),
                          "unemployment": rng.uniform(3, 9)} for f in map(str, range(20)) for y in range(2010, 2025)])


def test_forecasts_never_use_the_future():
    p = fake()
    base = study.backtest(study.add_lags(p)).query("year==2018")
    p.loc[p.year > 2018, ["snap", "unemployment"]] *= 5
    assert np.allclose(base.forecast, study.backtest(study.add_lags(p)).query("year==2018").forecast)


def test_no_change_forecast_is_last_year():
    p = fake()
    b = study.backtest(study.add_lags(p)).query("model=='no change' and year==2020").set_index("fips").forecast
    assert np.allclose(b, p[p.year == 2019].set_index("fips").snap.loc[b.index])
