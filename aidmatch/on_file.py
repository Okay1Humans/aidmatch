"""How many eligible children who aren't in WIC already get Medicaid or SNAP, and how to test ways of reaching them.
Nobody publishes matched records, so this gives a minimum: even if every child in WIC also had Medicaid or SNAP,
the children left over are on a state list and not in WIC. Run: python -m aidmatch.on_file"""
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
from scipy import stats

from .monitor import ROOT
from .national import KIDS, OUT as NATIONAL
from .states import STATES
from .warehouse import REPS

OUT = ROOT / "data" / "on_file"

# Pennsylvania children under 6, September 2025: Pennsylvania Partnerships for Children, 2025 State of Children's Health.
PA_MEDICAID_UNDER_6, PA_CHIP_UNDER_6 = 351_471, 30_640
# USDA, WIC eligibility and program reach in 2023, table 5.1: infants and children on Medicaid, or on SNAP only.
USDA_ON_FILE = 1_010_017 + 5_312_763 + 212_842 + 519_971
USDA_NOT_IN_WIC = 404_443 + 3_108_660 + 65_275 + 288_455
# CBPP, By Coordinating With Medicaid and SNAP (May 28, 2026), table 1: states contacting families found by matching records.
OUTREACH = "AK AZ HI ID IA KY ME MA MN MO NE NV NH NJ NM ND OH OK PA SC TN TX UT VT WV WI WY".split()
NO_ANSWER = ["KS", "VA"]
# CBPP and Benefits Data Trust, January 5, 2021, table 3: share enrolling (texted, not texted).
PILOTS = {"Massachusetts": (.068, .050), "Virginia": (.074, .070), "Colorado": (.061, .063), "Montana": (.026, .118)}


def count(code):
    """Children under 5 who have Medicaid themselves or live in a home with SNAP, with survey error."""
    k = pd.read_pickle(KIDS / f"{code}.pkl")
    t = k.loc[(k.HINS4 == 1) | (k.FS == 1), ["PWGTP", *REPS]].to_numpy(dtype=float).sum(0)
    return code, t[0], np.sqrt(4 / 80 * ((t[1:] - t[0]) ** 2).sum())


def families_needed(base, lift, power=.8, alpha=.05):
    """Families in each group for a two-sided test of two shares."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    new = base + lift
    return int(np.ceil(z ** 2 * (base * (1 - base) + new * (1 - new)) / lift ** 2))


def rejects(base, new, n, runs=20000, seed=3):
    """Share of simulated trials that find a difference."""
    rng = np.random.default_rng(seed)
    a, b = rng.binomial(n, base, runs) / n, rng.binomial(n, new, runs) / n
    z = (b - a) / np.sqrt((a * (1 - a) + b * (1 - b)) / n)
    return float((abs(z) > stats.norm.ppf(.975)).mean())


def compare_states(t, runs=20000, seed=5):
    """Enrollment in states that contact matched families, against states that don't. Shuffle test for chance."""
    d = t[~t.state.isin(NO_ANSWER)]
    yes, x = d.state.isin(OUTREACH).to_numpy(), d.rate.to_numpy()
    gap = lambda m: x[m].mean() - x[~m].mean()
    rng = np.random.default_rng(seed)
    chance = np.array([gap(rng.permutation(yes)) for _ in range(runs)])
    se = np.sqrt(x[yes].var(ddof=1) / yes.sum() + x[~yes].var(ddof=1) / (~yes).sum())
    df = se ** 4 / ((x[yes].var(ddof=1) / yes.sum()) ** 2 / (yes.sum() - 1) + (x[~yes].var(ddof=1) / (~yes).sum()) ** 2 / ((~yes).sum() - 1))
    g, half = gap(yes), stats.t.ppf(.975, df) * se
    return {"with": int(yes.sum()), "without": int((~yes).sum()), "rate_with": float(x[yes].mean()), "rate_without": float(x[~yes].mean()),
            "gap": float(g), "low": float(g - half), "high": float(g + half), "p": float((abs(chance) >= abs(g) - 1e-12).mean())}


def analyze():
    t = pd.read_csv(NATIONAL / "states.csv")[["state", "name", "eligible", "enrolled", "missing", "rate"]]
    with ThreadPoolExecutor(8) as pool:
        t = t.merge(pd.DataFrame(pool.map(count, STATES), columns=["state", "on_file", "se"]), on="state")
    t["at_least"] = (t.on_file - t.enrolled).clip(lower=0)
    t["share"], t["outreach"] = t.at_least / t.missing, t.state.isin(OUTREACH)
    pa = t.set_index("state").loc["PA"]
    official = PA_MEDICAID_UNDER_6 * 5 / 6                       # the count covers ages 0 to 5; WIC stops at 5
    base, lift = PILOTS["Virginia"][1], .01
    n = families_needed(base, lift)
    gains = {k: a - b for k, (a, b) in PILOTS.items()}
    s = {"pa": {"on_file": pa.on_file, "at_least": pa.at_least, "low": pa.at_least - 1.96 * pa.se, "high": pa.at_least + 1.96 * pa.se, "share": pa.share,
                "missing": pa.missing, "official_medicaid": official, "official_at_least": official - pa.enrolled, "worst_case": pa.at_least - PA_CHIP_UNDER_6},
         "us": {"on_file": t.on_file.sum(), "at_least": t.at_least.sum(), "se": np.sqrt((t.se ** 2).sum()), "share": t.at_least.sum() / t.missing.sum(),
                "floor_rate": t.at_least.sum() / t.on_file.sum(), "usda_rate": USDA_NOT_IN_WIC / USDA_ON_FILE, "usda_not_in_wic": USDA_NOT_IN_WIC},
         "states_over_half": int((t.share > .5).sum()), "outreach": compare_states(t),
         "pilots": PILOTS, "texting": {"virginia": gains["Virginia"] * pa.at_least, "massachusetts": gains["Massachusetts"] * pa.at_least},
         "trial": {"base": base, "lift": lift, "per_group": n, "power": rejects(base, base + lift, n), "false_alarms": rejects(base, base, n),
                   "per_group_virginia": families_needed(base, round(gains["Virginia"], 4))}}
    OUT.mkdir(parents=True, exist_ok=True)
    t.round(4).to_csv(OUT / "states.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(s, indent=1, default=float))
    return t, s


if __name__ == "__main__":
    t, s = analyze()
    print(t.sort_values("share").round(3).to_string())
    print(json.dumps(s, indent=1, default=float))
