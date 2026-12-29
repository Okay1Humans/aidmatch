"""County study: can simple public data predict next year's SNAP enrollment in Pennsylvania?"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from .monitor import ROOT, connect

RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "study"
FIRST_TEST, LAST = 2014, 2024


def build_panel(con):
    """Clean three federal files into one table, then join them in SQL."""
    snap = pd.read_csv(RAW / "cntysnap.csv", skiprows=2, dtype=str)
    snap = snap[(snap["State FIPS code"] == "42") & (snap["County FIPS code"] != "000")]
    snap = snap.melt(["State FIPS code", "County FIPS code", "Name"], var_name="year", value_name="snap")
    snap["fips"] = snap["State FIPS code"] + snap["County FIPS code"]
    snap["year"] = snap.year.str.extract(r"(\d{4})").astype(int)
    snap["snap"] = pd.to_numeric(snap.snap.str.replace(",", "").str.strip(), errors="coerce")
    snap["county"] = snap.Name.str.replace(" County, PA", "").str.strip()
    pov = []
    for f in sorted(RAW.glob("est*-pa.txt")):
        for line in f.read_text(encoding="latin-1").splitlines():
            p = line.split()
            if int(p[1]):
                pov.append(("42" + p[1].zfill(3), 2000 + int(f.name[3:5]), int(p[2]), float(p[5])))
    pov = pd.DataFrame(pov, columns=["fips", "year", "poverty", "poverty_rate"])
    un = pd.read_csv(RAW / "bls_laus_pa.csv", dtype={"fips": str})
    un["rate"] = pd.to_numeric(un.unemployment_rate, errors="coerce")
    un = un[un.period.between("M01", "M07")]          # only months known by the July count
    un = un.groupby(["fips", "year"]).rate.agg(["mean", "count"]).reset_index()
    un.columns = ["fips", "year", "unemployment", "months"]
    for name, t in (("snap_raw", snap[["fips", "county", "year", "snap"]]), ("poverty_raw", pov), ("unemployment_raw", un)):
        t.to_sql(name, con, if_exists="replace", index=False)
    panel = pd.read_sql("""
        SELECT s.fips, s.county, s.year, s.snap, p.poverty, p.poverty_rate, u.unemployment,
               100.0 * p.poverty / p.poverty_rate AS population
        FROM snap_raw s JOIN poverty_raw p USING(fips, year) LEFT JOIN unemployment_raw u USING(fips, year)
        WHERE s.year BETWEEN 2010 AND ? ORDER BY s.fips, s.year""", con, params=(LAST,))
    assert panel.groupby("year").fips.nunique().eq(67).all() and panel.fips.nunique() == 67
    assert not panel.duplicated(["fips", "year"]).any() and panel.notna().all().all()
    return panel


def add_lags(panel):
    d = panel.sort_values(["fips", "year"]).copy()
    d["log_snap"] = np.log(d.snap)
    g = d.groupby("fips")
    d["growth"] = g.log_snap.diff()                    # this year's growth, known at forecast time
    d["du"] = g.unemployment.diff()
    d["target"] = g.log_snap.shift(-1) - d.log_snap    # next year's growth, what we want
    return d


MODELS = ("no change", "same growth", "regression")


def backtest(d):
    """Each test year is forecast using only earlier years."""
    rows = []
    for year in range(FIRST_TEST, LAST + 1):
        train = d[(d.year + 1 < year)].dropna(subset=["target", "growth", "du"])
        now = d[d.year == year - 1]
        fit = smf.ols("target ~ growth + du + unemployment", train).fit()
        guess = {"no change": 0 * now.growth, "same growth": now.growth, "regression": fit.predict(now)}
        actual = np.exp(now.log_snap + now.target)
        for m in MODELS:
            pred = np.exp(now.log_snap + guess[m])
            rows.append(pd.DataFrame({"fips": now.fips, "county": now.county, "year": year, "model": m,
                                      "actual": actual, "forecast": pred, "ape": (pred / actual - 1).abs() * 100}))
    return pd.concat(rows, ignore_index=True)


def compare(bt, model, base="no change", draws=5000, seed=1):
    """Error difference with a 95% interval. Whole years are resampled because
    all counties move together inside a year, so there are only a few independent tests."""
    by_year = bt.pivot_table(index="year", columns="model", values="ape", aggfunc="mean")
    diff = (by_year[model] - by_year[base]).to_numpy()
    rng = np.random.default_rng(seed)
    boot = rng.choice(diff, (draws, len(diff))).mean(1)
    return {"model": model, "difference": diff.mean(), "low": np.quantile(boot, .025), "high": np.quantile(boot, .975),
            "years_better": int((diff < 0).sum()), "years": len(diff)}


def unusual_counties(panel):
    """Counties whose SNAP share is far from what poverty and unemployment suggest."""
    d = panel[panel.year == LAST].copy()
    d["snap_share"] = 100 * d.snap / d.population
    fit = smf.ols("snap_share ~ poverty_rate + unemployment", d).fit()
    inf = fit.get_influence()
    d["expected_share"], d["gap"] = fit.fittedvalues, fit.resid
    d["t"] = inf.resid_studentized_external
    robust = fit.get_robustcov_results("HC3")
    coef = [{"term": n, "estimate": b, "low": lo, "high": hi, "p": p} for n, b, (lo, hi), p in
            zip(fit.model.exog_names, robust.params, robust.conf_int(), robust.pvalues)]
    return d.sort_values("gap"), coef, fit.rsquared


def main():
    OUT.mkdir(exist_ok=True)
    con = connect()
    panel = build_panel(con)
    d = add_lags(panel)
    bt = backtest(d)
    gaps, coef, r2 = unusual_counties(panel)
    state = pd.read_csv(ROOT / "data" / "snap_state_monthly.csv").set_index("month").persons
    # Forecast July 2025 and 2026 from data ending July 2024, then compare with DHS's own count.
    train = d.dropna(subset=["target", "growth", "du"])
    fit = smf.ols("target ~ growth + du + unemployment", train).fit()
    last = d[d.year == LAST]
    total_2024 = float(last.snap.sum())
    f2025 = {"no change": total_2024, "same growth": float((last.snap * np.exp(last.growth)).sum()),
             "regression": float((last.snap * np.exp(fit.predict(last))).sum())}
    result = {
        "error_by_model": bt.groupby("model").ape.mean().loc[list(MODELS)].round(2).to_dict(),
        "versus_no_change": [compare(bt, m) for m in MODELS[1:]],
        "r2_2024": r2, "coefficients": coef,
        "snap_2024_census": total_2024, "forecast_2025": f2025,
        "actual_2025_dhs": int(state["2025-07"]), "actual_2026_dhs": int(state["2026-07"]),
        "test_years": [FIRST_TEST, LAST],
    }
    panel.to_csv(OUT / "county_panel.csv", index=False)
    bt.round(3).to_csv(OUT / "backtest.csv", index=False)
    gaps.round(3).to_csv(OUT / "county_gaps_2024.csv", index=False)
    (OUT / "results.json").write_text(json.dumps(result, indent=1, default=float))
    return result, bt, gaps


if __name__ == "__main__":
    r, bt, gaps = main()
    print(json.dumps(r, indent=1, default=float))
    print(bt.pivot_table(index="year", columns="model", values="ape").round(1))
    c = ["county", "snap_share", "expected_share", "gap", "t", "poverty_rate"]
    print(gaps[c].head(6).round(1), gaps[c].tail(6).round(1), sep="\n")
