"""Forecast WIC enrollment three months ahead for every state. Models are chosen on one year and judged on the next."""
import json

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .monitor import ROOT
from .national import NAMES
from .warehouse import RAW, sheet

OUT = ROOT / "data" / "forecast"
H = 3
CHOOSE, JUDGE = ("2024-10", "2025-09"), ("2025-10", "2026-09")


def load():
    """Total participants by state and month, October 2021 to September 2026."""
    from datetime import datetime
    rows = []
    for fy in range(2022, 2027):
        s = sheet(RAW / f"wicagencies{fy}ytd-12.xlsx", "Total Number of Participants")
        head = next(r for r in s if any(isinstance(c, datetime) for c in r))
        for r in s:
            if r[0] and str(r[0]).strip() in NAMES.values():
                rows += [(str(r[0]).strip(), pd.Period(d, "M"), float(v)) for d, v in zip(head, r) if isinstance(d, datetime) and isinstance(v, (int, float))]
    return pd.DataFrame(rows, columns=["area", "month", "people"]).drop_duplicates(["area", "month"]).pivot(index="month", columns="area", values="people").sort_index()


def table(wide, h=H):
    """One row per place and month. Every column uses only what was known in that month."""
    y = np.log(wide)
    f = {"g1": y.diff(1), "g3": y.diff(3), "g6": y.diff(6), "g12": y.diff(12), "same_season": y.shift(12 - h) - y.shift(12)}
    f["everyone_g1"] = pd.DataFrame({c: y.diff(1).median(axis=1) for c in y})
    f["everyone_g3"] = pd.DataFrame({c: y.diff(3).median(axis=1) for c in y})
    f["everyone_season"] = pd.DataFrame({c: f["same_season"].median(axis=1) for c in y})
    f["now"], f["target"] = y, y.shift(-h) - y
    d = pd.concat({k: v.stack(future_stack=True) for k, v in f.items()}, axis=1).reset_index()
    d.columns = ["origin", "area", *f]
    d["due"] = d.origin + h
    return d.dropna()


COLS = ["g1", "g3", "g6", "g12", "same_season", "everyone_g1", "everyone_g3", "everyone_season"]


def predict(train, now):
    """Each model's forecast of growth over the next h months."""
    ridge = make_pipeline(StandardScaler(), RidgeCV(np.logspace(-2, 4, 25))).fit(train[COLS], train.target)
    trees = GradientBoostingRegressor(loss="absolute_error", n_estimators=150, max_depth=2, learning_rate=.05, subsample=.7, min_samples_leaf=20, random_state=0).fit(train[COLS], train.target)
    out = {"no change": 0 * now.g1, "last year's season": now.same_season, "shared season": now.everyone_season,
           "recent trend": now.g3 / 2, "ridge regression": ridge.predict(now[COLS]), "boosted trees": trees.predict(now[COLS])}
    out["average of season and trend"] = (np.asarray(out["shared season"]) + np.asarray(out["recent trend"])) / 2
    out["average of all models"] = np.mean([np.asarray(out[k]) for k in ("shared season", "recent trend", "ridge regression", "boosted trees")], axis=0)
    return out


def backtest(d, start, end):
    rows = []
    for due in pd.period_range(start, end, freq="M"):
        now = d[d.due == due]
        train = d[d.due <= now.origin.iloc[0]]        # only outcomes already known when the forecast is made
        for m, g in predict(train, now).items():
            rows.append(pd.DataFrame({"area": now.area, "due": str(due), "model": m, "actual": np.exp(now.now + now.target), "forecast": np.exp(now.now + np.asarray(g))}))
    b = pd.concat(rows)
    b["miss"] = 100 * (b.forecast / b.actual - 1).abs()
    return b


def compare(b, model, base="no change", draws=5000, seed=3):
    """Average gain over the base. Months in a row share outcomes, so blocks of three months are resampled."""
    w = b.groupby(["due", "model"]).miss.mean().unstack()
    gain = (w[base] - w[model]).to_numpy()
    rng = np.random.default_rng(seed)
    n, k = len(gain), 3
    starts = rng.integers(0, n, (draws, int(np.ceil(n / k))))
    boot = gain[(starts[..., None] + np.arange(k)) % n].reshape(draws, -1)[:, :n].mean(1)
    return {"miss": float(w[model].mean()), "base_miss": float(w[base].mean()), "improvement": float(100 * gain.mean() / w[base].mean()),
            "gain": float(gain.mean()), "low": float(np.quantile(boot, .025)), "high": float(np.quantile(boot, .975)), "months_better": int((gain > 0).sum()), "months": n}


def main():
    OUT.mkdir(exist_ok=True)
    wide = load()
    assert wide.shape == (60, 51) and wide.notna().all().all()
    d = table(wide)
    choose, judge = backtest(d, *CHOOSE), backtest(d, *JUDGE)
    first = choose.groupby("model").miss.mean().sort_values()
    best = first.index[0]
    r = {"picked": best, "chosen_on": first.round(3).to_dict(), "judged_on": judge.groupby("model").miss.mean().round(3).to_dict(), "result": compare(judge, best)}
    judge.to_csv(OUT / "judge.csv", index=False)
    # A second, separate test: the same method, unchanged, on Pennsylvania counties. Decided before looking:
    # main result uses counties with 1,000 or more participants, where a few families don't swing the percentage.
    c = pd.read_csv(ROOT / "data/county/enrollment.csv")
    c["month"] = pd.PeriodIndex(c.month, freq="M")
    c = c.pivot(index="month", columns="county", values="people").astype(float)
    big = c.columns[c.mean() >= 1000]
    tests = {}
    for name, cols in (("large counties", big), ("all counties", c.columns)):
        b = backtest(table(c[cols]), "2023-12", "2026-11")
        tests[name] = {"places": len(cols), **compare(b, best), "all_models": b.groupby("model").miss.mean().round(3).to_dict()}
        if name == "large counties":
            b.to_csv(OUT / "county_test.csv", index=False)
    r["county_test"] = tests
    (OUT / "results.json").write_text(json.dumps(r, indent=1))
    return r


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
