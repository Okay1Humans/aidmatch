"""What could an out-of-date income table cost families? Survey statistics, a financial model, and tests."""
import json, sqlite3

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

from .warehouse import DB, OUT, build, quality, query

RNG = np.random.default_rng(2026)
MONTHS_OLD = 6                                   # July through December 2026


def survey_se(point, replicates):
    return float(np.sqrt(4 / 80 * np.sum((np.asarray(replicates) - point) ** 2)))


def smooth_gap(con, state):
    """The gap is a thin slice of incomes, so few surveyed children land in it. Instead of counting them,
    estimate the income curve near the limit from all children and measure the slice under it."""
    d = pd.read_sql("SELECT child_id, weight, income_2026/new_limit AS r, old_limit/new_limit AS cut FROM child_status "
                    "WHERE state=? AND NOT auto_qualified AND income_2026 > 0", con, params=(state,))
    w = pd.read_sql("SELECT w.child_id, w.replicate, w.weight FROM child_weight w JOIN child_status s USING(child_id) "
                    "WHERE s.state=? AND NOT s.auto_qualified AND s.income_2026 > 0", con, params=(state,))
    w = w.pivot(index="child_id", columns="replicate", values="weight").loc[d.child_id].to_numpy()
    x = np.log(d.r.to_numpy())
    full = d.weight.to_numpy()
    n_eff = full.sum() ** 2 / (full ** 2).sum()
    mean = np.average(x, weights=full)
    sd = np.sqrt(np.average((x - mean) ** 2, weights=full))
    h = 0.9 * min(sd, stats.iqr(x) / 1.34) * n_eff ** -0.2
    cut = np.log(d.cut.mean())
    share = lambda h: stats.norm.cdf((0 - x) / h) - stats.norm.cdf((cut - x) / h)     # each child's kernel inside the slice
    est = float(share(h) @ full)
    se = survey_se(est, share(h) @ w)
    # Does a textbook income curve fit? Compare lognormal and gamma by weighted likelihood.
    r = np.exp(x)
    gm, gv = np.average(r, weights=full), np.average((r - np.average(r, weights=full)) ** 2, weights=full)
    fits = {"lognormal": stats.lognorm(sd, scale=np.exp(mean)), "gamma": stats.gamma(gm ** 2 / gv, scale=gv / gm)}
    order = np.argsort(r)
    ecdf = np.cumsum(full[order]) / full.sum()
    table = {k: {"loglik": float(np.average(f.logpdf(r), weights=full)), "max_distance": float(np.abs(f.cdf(r[order]) - ecdf).max()),
                 "gap_children": float((f.cdf(1) - f.cdf(np.exp(cut))) * full.sum())} for k, f in fits.items()}
    grid = np.linspace(0, 4, 161)
    dens = [(stats.norm.pdf((np.log(g) - x) / h) @ full) / h / g * .025 if g > 0 else 0 for g in grid]
    return {"estimate": est, "se": se, "bandwidth": h, "children_used": len(d), "cut": float(np.exp(cut)),
            "half_bandwidth": float(share(h / 2) @ full), "double_bandwidth": float(share(h * 2) @ full), "curves": table}, \
        pd.DataFrame({"state": state, "income_over_limit": grid, "children": dens})


def simulate(gap, se, eligible, eligible_se, enrolled, monthly_costs, draws=40000):
    """Food benefits at stake over the six months. How many families were put off by the old table is unknown,
    so it is not guessed: results are given for several what-if rates."""
    kids = np.maximum(RNG.normal(gap, se, draws), 0)
    takeup = np.clip(enrolled / np.maximum(RNG.normal(eligible, eligible_se, draws), 1), 0, 1)
    cost = RNG.choice(monthly_costs, (draws, MONTHS_OLD)).sum(1)
    full = kids * takeup * cost
    out = [{"put_off": p, "middle": float(np.median(full * p)), "low": float(np.quantile(full * p, .05)),
            "high": float(np.quantile(full * p, .95))} for p in (.05, .10, .25, .50, 1)]
    drivers = {k: float(stats.spearmanr(v, full).statistic ** 2) for k, v in (("children in the gap", kids), ("take-up", takeup), ("food cost", cost))}
    total = sum(drivers.values())
    return out, {k: v / total for k, v in drivers.items()}, float(np.mean(takeup))


def not_enrolled(eligible, eligible_se, enrolled, yearly_cost, draws=40000):
    """Children who appear to qualify but aren't in WIC, and a year of food benefits at the average cost."""
    kids = RNG.normal(eligible, eligible_se, draws) - enrolled
    band = lambda v: {"middle": float(np.median(v)), "low": float(np.quantile(v, .025)), "high": float(np.quantile(v, .975))}
    return {"children": band(kids), "yearly_value": band(kids * yearly_cost)}


def match_national(con, yearly_cost, draws=40000):
    """If Pennsylvania reached the same share of eligible children at each age as the country does, how many more would that be?"""
    e = query(con, "05_eligible_by_age.sql")
    e = e[e.state == "Pennsylvania"].merge(pd.read_csv(OUT.parent / "usda_coverage_2023.csv"), on="age")
    behind = (e.united_states - e.pennsylvania) / 100
    total = (RNG.normal(e.estimate, e.standard_error, (draws, len(e))) * behind.to_numpy()).sum(1)
    return {"by_age": [{"age": int(a), "eligible": float(n), "more_children": float(n * b)} for a, n, b in zip(e.age, e.estimate, behind)],
            "children": float(np.median(total)), "low": float(np.quantile(total, .025)), "high": float(np.quantile(total, .975)),
            "yearly_value": float(np.median(total) * yearly_cost)}


def county_effect(con):
    """Within a county, does SNAP rise when unemployment rises? County and year effects, errors grouped by county."""
    d = pd.read_sql("SELECT * FROM county_year", con)
    d["log_snap"] = np.log(d.snap)
    naive = smf.ols("log_snap ~ unemployment", d).fit()
    fit = smf.ols("log_snap ~ unemployment + C(fips) + C(year)", d).fit(cov_type="cluster", cov_kwds={"groups": d.fips.astype("category").cat.codes})
    lo, hi = fit.conf_int().loc["unemployment"]
    d[["fips", "year", "log_snap", "unemployment"]].to_csv(OUT / "for_r_county.csv", index=False)
    return {"effect": fit.params["unemployment"], "low": lo, "high": hi, "p": fit.pvalues["unemployment"], "plain_se": float(
        smf.ols("log_snap ~ unemployment + C(fips) + C(year)", d).fit().bse["unemployment"]), "without_controls": naive.params["unemployment"], "rows": len(d)}


def link_test(con, draws=20000):
    """Do government links break more often than others? Labels are shuffled inside each group,
    because some groups keep all their links in better shape."""
    d = pd.read_sql("SELECT group_id, is_government g, status='broken' b FROM link_check", con)
    rate = lambda b: b[d.g == 1].mean() - b[d.g == 0].mean()
    sizes = d.groupby("group_id").agg(n=("b", "size"), broken=("b", "sum"), gov=("g", "sum"))
    seen = d[(d.g == 1)].b.sum()
    null = RNG.hypergeometric(sizes.broken, sizes.n - sizes.broken, sizes.gov, (draws, len(sizes))).sum(1)
    expected = null.mean()
    p = (np.sum(np.abs(null - expected) >= abs(seen - expected)) + 1) / (draws + 1)
    table = pd.crosstab(d.g, d.b).to_numpy()
    pd.DataFrame(table, index=["other", "government"], columns=["fine", "broken"]).to_csv(OUT / "for_r_links.csv")
    return {"government": float(d[d.g == 1].b.mean()), "other": float(d[d.g == 0].b.mean()), "difference": float(rate(d.b)),
            "broken_government": int(seen), "expected_if_equal": float(expected), "p_within_groups": float(p),
            "p_ignoring_groups": float(stats.chi2_contingency(table)[1]), "government_links": int(d.g.sum())}


def forecast_ranges(level=.9):
    """Ranges for next year's county count, built only from earlier errors, then scored on whether they held."""
    b = pd.read_csv(OUT.parent / "study" / "backtest.csv", dtype={"fips": str})
    b = b[b.model == "no change"].assign(e=lambda x: np.log(x.actual / x.forecast))
    rows = []
    for y in range(2017, 2025):
        past, now = b[b.year < y].e.abs(), b[b.year == y]
        q = np.quantile(past, min(1, level * (1 + 1 / len(past))))
        rows.append({"year": y, "width": 100 * (np.exp(q) - 1), "held": float((now.e.abs() <= q).mean())})
    t = pd.DataFrame(rows)
    return {"promised": level, "held": float(t.held.mean()), "by_year": rows}


def main():
    con, facts = build()
    checks = quality(con, facts)
    checks.to_csv(OUT / "quality.csv", index=False)
    gap = query(con, "02_gap_estimate.sql")
    gap.to_csv(OUT / "gap.csv", index=False)
    rec = query(con, "03_reconcile_wic.sql")
    rec.to_csv(OUT / "reconcile.csv", index=False)
    query(con, "04_county_trends.sql").to_csv(OUT / "county_trends.csv", index=False)
    result, curves = {"inflation": facts["inflation"], "months_old": MONTHS_OLD, "states": {}}, []
    for state in ("Pennsylvania", "Connecticut"):
        g = gap[gap.state == state].set_index("measure")
        s, curve = smooth_gap(con, state)
        curves.append(curve)
        cost = pd.read_sql("SELECT month, value FROM wic_month WHERE state=? AND measure='food_cost' AND month>='2026-01' ORDER BY month", con, params=(state,))
        enrolled = con.execute("SELECT SUM(v) FROM (SELECT AVG(value) v FROM wic_month WHERE state=? AND measure IN('infants','children') "
                               "AND month BETWEEN '2025-10' AND '2026-09' GROUP BY measure)", (state,)).fetchone()[0]
        sims, drivers, takeup = simulate(s["estimate"], s["se"], g.loc["eligible", "estimate"], g.loc["eligible", "standard_error"], enrolled, cost.value.to_numpy())
        result["states"][state] = {"smooth": s, "counted": g[["sample", "estimate", "standard_error"]].to_dict("index"), "enrolled": enrolled,
                                   "not_enrolled": not_enrolled(g.loc["eligible", "estimate"], g.loc["eligible", "standard_error"], enrolled, 12 * cost.value.mean()),
                                   "takeup": takeup, "monthly_cost": float(cost.value.mean()), "scenarios": sims, "uncertainty_from": drivers}
    pd.concat(curves).to_csv(OUT / "income_curve.csv", index=False)
    result["match_national"] = match_national(con, 12 * result["states"]["Pennsylvania"]["monthly_cost"])
    result |= {"county_effect": county_effect(con), "links": link_test(con), "ranges": forecast_ranges(),
               "tables": {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("household", "child", "child_weight", "wic_month", "wic_year", "county_year", "link_check")},
               "reconcile": {"rows": len(rec), "before": int((rec.percent_apart.abs() > .1).sum()), "after": int((rec.percent_apart_after_fix.abs() > .1).sum())}}
    (OUT / "results.json").write_text(json.dumps(result, indent=1, default=float))
    return result, checks


if __name__ == "__main__":
    r, c = main()
    print(c[["check", "found", "expected", "passed"]].to_string()); print(json.dumps(r, indent=1, default=float))
