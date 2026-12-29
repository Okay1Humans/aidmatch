"""The WIC enrollment estimate for all 50 states and DC, tested against USDA's official rates.
`python -m aidmatch.national fetch` downloads each state's Census files, keeps young children, and deletes the download.
`python -m aidmatch.national` runs the analysis."""
import io, json, re, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
from scipy import stats

from .monitor import ROOT
from .states import POVERTY, STATES
from .warehouse import REPS, inflation, wic_tables

OUT = ROOT / "data" / "national"
KIDS = ROOT / "data" / "raw" / "children"
BASE = "https://www2.census.gov/programs-surveys/acs/data/pums/2024/1-Year"
NAMES = dict(zip(STATES, "Alabama,Alaska,Arizona,Arkansas,California,Colorado,Connecticut,Delaware,District of Columbia,Florida,Georgia,Hawaii,Idaho,Illinois,Indiana,Iowa,Kansas,Kentucky,Louisiana,Maine,Maryland,Massachusetts,Michigan,Minnesota,Mississippi,Missouri,Montana,Nebraska,Nevada,New Hampshire,New Jersey,New Mexico,New York,North Carolina,North Dakota,Ohio,Oklahoma,Oregon,Pennsylvania,Rhode Island,South Carolina,South Dakota,Tennessee,Texas,Utah,Vermont,Virginia,Washington,West Virginia,Wisconsin,Wyoming".split(",")))


def reduce_state(code):
    """Download one state's household and person files, keep children under 5, and note how many records were read."""
    done = KIDS / f"{code}.pkl"
    if done.exists():
        return
    def table(kind, cols, types):
        for attempt in range(3):
            try:
                raw = requests.get(f"{BASE}/csv_{kind}{code.lower()}.zip", timeout=(15, 120)).content
                z = zipfile.ZipFile(io.BytesIO(raw))
                return pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))), usecols=cols, dtype=types)
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(3)
    h = table("h", ["SERIALNO", "TYPEHUGQ", "NP", "HINCP", "ADJINC", "FS"], {"SERIALNO": str})
    p = table("p", ["SERIALNO", "AGEP", "HINS4", "PWGTP", *REPS], {"SERIALNO": str, "AGEP": "int16", "HINS4": "int8", "PWGTP": "int32", **{r: "int32" for r in REPS}})
    kids = p[p.AGEP < 5].merge(h[(h.TYPEHUGQ == 1) & (h.NP > 0)], on="SERIALNO")
    kids.attrs = {"people_read": len(p), "homes_read": len(h), "population": int(p.PWGTP.sum())}
    kids.to_pickle(done)


def fetch():
    KIDS.mkdir(parents=True, exist_ok=True)
    big = ["CA", "TX", "FL", "NY"]                    # biggest first, a few at a time, to keep memory low
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(reduce_state, big + [s for s in STATES if s not in big]))
    print(len(list(KIDS.glob("*.pkl"))), "states ready")


def estimate(code, growth):
    k = pd.read_pickle(KIDS / f"{code}.pkl")
    first, extra = POVERTY.get(code, POVERTY[""])[2026]
    income = k.HINCP * k.ADJINC / 1e6 * growth
    limit = np.ceil((1.85 * (first + extra * (k.NP - 1))).round(6))
    covered = (k.HINS4 == 1).groupby(k.SERIALNO).transform("any") | (k.FS == 1)
    ok = ((income <= limit) | covered).to_numpy()
    w = k[["PWGTP", *REPS]].to_numpy(dtype=float)
    total = w[ok].sum(0)
    baby = w[ok & (k.AGEP == 0).to_numpy()].sum(0)
    return {"state": code, "name": NAMES[code], "eligible": total[0], "se": np.sqrt(4 / 80 * ((total[1:] - total[0]) ** 2).sum()),
            "baby_share": baby[0] / total[0], "children_sampled": len(k), **k.attrs}


def enrolled():
    """Average monthly infants and children, fiscal 2026, with tribal programs added to the state they sit in."""
    m = pd.DataFrame(wic_tables()[0], columns=["state", "month", "measure", "value"])
    m = m[m.month.between("2025-10", "2026-09")].pivot_table(index="state", columns="measure", values="value", aggfunc="mean")
    out = {}
    for code, name in NAMES.items():
        rows = [s for s in m.index if s == name or s.endswith(f", {code}")]
        out[code] = (m.loc[rows, "infants"].sum() + m.loc[rows, "children"].sum(), m.loc[name, "food_cost"], len(rows) - 1)
    return pd.DataFrame.from_dict(out, orient="index", columns=["enrolled", "food_cost", "tribal_programs"])


def usda_rates(pdf):
    """Table D.10 of USDA's 2023 report: coverage of eligible infants and children, by state."""
    import pypdf
    r, rows = pypdf.PdfReader(pdf), []
    for page in r.pages[137:142]:
        for line in (page.extract_text() or "").splitlines():
            m = re.match(r"([A-Z][A-Za-z. ]+?) ([\d.*† ]+)$", line.strip())
            v = [np.nan if x == "†" else float(x.strip("*")) for x in m.group(2).split()] if m else []
            if len(v) == 18:                          # nine groups, each a rate and its error; † means USDA withheld it
                rows.append(({"Columbia": "District of Columbia"}.get(m.group(1), m.group(1)), v[0], v[2], v[16]))
    return pd.DataFrame(rows, columns=["name", "usda_babies", "usda_children", "usda_all"]).drop_duplicates("name")


def analyze(draws=20000, seed=7):
    growth = inflation()
    with ThreadPoolExecutor(8) as pool:
        t = pd.DataFrame(pool.map(lambda s: estimate(s, growth), STATES)).set_index("state").join(enrolled())
    t["rate"] = t.enrolled / t.eligible
    t["rate_se"] = t.rate * t.se / t.eligible
    t = t.reset_index().merge(pd.read_csv(OUT / "usda_rates.csv"), on="name", how="left")
    t["usda_rate"] = (t.baby_share * t.usda_babies + (1 - t.baby_share) * t.usda_children) / 100
    gap = t.rate - t.usda_rate
    rng = np.random.default_rng(seed)
    e = rng.normal(t.eligible, t.se, (draws, len(t)))
    rates = t.enrolled.to_numpy() / e
    rank = (rates.argsort(1).argsort(1) + 1)          # 1 = lowest enrollment
    t["rank"], t["rank_low"], t["rank_high"] = t.rate.rank().astype(int), np.quantile(rank, .025, 0), np.quantile(rank, .975, 0)
    missing = e.sum(1) - t.enrolled.sum()
    top = np.quantile(t.rate, .75)                    # what a top-quarter state manages
    extra = np.maximum(top - t.rate, 0) * t.eligible
    t["extra_at_top_quarter"], t["missing"] = extra, t.eligible - t.enrolled
    pa = t[t.state == "PA"].index[0]
    s = {"people_read": int(t.people_read.sum()), "homes_read": int(t.homes_read.sum()), "children_sampled": int(t.children_sampled.sum()), "population": int(t.population.sum()),
         "eligible": float(t.eligible.sum()), "enrolled": float(t.enrolled.sum()), "missing": float(np.median(missing)), "missing_low": float(np.quantile(missing, .025)), "missing_high": float(np.quantile(missing, .975)),
         "rate": float(t.enrolled.sum() / t.eligible.sum()), "correlation": float(stats.pearsonr(t.rate, t.usda_rate)[0]), "rank_correlation": float(stats.spearmanr(t.rate, t.usda_rate)[0]),
         "average_miss": float(gap.abs().mean() * 100), "bias": float(gap.mean() * 100), "within_5": int((gap.abs() <= .05).sum()),
         "pa_rank": int(t["rank"][pa]), "pa_rank_low": int(t.rank_low[pa]), "pa_rank_high": int(t.rank_high[pa]), "pa_bottom_10": float((rank[:, pa] <= 10).mean()),
         "top_quarter_rate": float(top), "extra_children": float(extra.sum()), "extra_value": float((extra * t.food_cost * 12).sum())}
    t.round(4).to_csv(OUT / "states.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(s, indent=1))
    return t, s


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["fetch"]:
        fetch()
    else:
        t, s = analyze()
        print(t[["state", "eligible", "se", "enrolled", "rate", "usda_rate", "usda_all", "rank", "rank_low", "rank_high", "tribal_programs"]].sort_values("rate").round(3).to_string())
        print(json.dumps(s, indent=1))
