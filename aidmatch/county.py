"""Pennsylvania by county: who is enrolled, who probably qualifies, and where outreach would reach the most children."""
import io, json, re, zipfile

import numpy as np
import pandas as pd
import pypdf
from scipy.optimize import Bounds, LinearConstraint, milp

from .monitor import ROOT
from .warehouse import RAW as RAWDIR, inflation

RAW, OUT = RAWDIR / "county", ROOT / "data" / "county"
KIDS = ["Children", "InfantsFullyBreastfed", "InfantsFullyFormula-fed", "InfantsPartiallyBreastfed"]
TYPES = ["Children", "FullyBreastfeeding", *KIDS[1:], "PartiallyBreastfeeding", "WomanPostPartum", "WomanPregnant", "Grand Total"]
BANDS = [0, 50, 75, 100, 125, 150, 175, 185, 200, 300, 400, 500, 10 ** 6]


def enrollment():
    """72 monthly pages of a state PDF as one table, checked against the state's other PDF."""
    rows = []
    for page in pypdf.PdfReader(RAW / "pa_wic_by_type.pdf").pages:
        text = page.extract_text().replace("\xa0", " ")
        month = pd.Period(re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) 20\d\d", text).group(0), "M")
        for line in text.splitlines():
            m = re.match(r"([A-Z][A-Za-z]+)\*? ((?:[\d,]+ ?){9})$", line.strip())
            if m and len(m.group(2).split()) == 9 and m.group(1) not in ("Total", "Statewide"):
                rows.append((month, m.group(1), *(int(x.replace(",", "")) for x in m.group(2).split())))
    t = pd.DataFrame(rows, columns=["month", "county", *TYPES]).drop_duplicates(["month", "county"])
    other = []
    for page in pypdf.PdfReader(RAW / "pa_wic_by_county.pdf").pages:
        text = page.extract_text().replace("\xa0", " ")
        month = pd.Period(re.search(r"for (\w+ 20\d\d)", text).group(1), "M")
        other += [(month, c, int(n.replace(",", ""))) for c, n in re.findall(r"([A-Z][A-Za-z]+)\*? (\d[\d,]*)(?= |$)", text, re.M) if c not in ("for",)]
    other = pd.DataFrame(other, columns=["month", "county", "people"]).drop_duplicates(["month", "county"])
    names = places().county
    return t[t.county.isin(names)], other[other.county.isin(names)]


def complete(t, other):
    """Tiny counties sometimes have a blank cell, which makes the type columns unreadable. Their total comes from the
    other PDF, and the number of children from that county's usual share. Filled rows are marked."""
    t = t.assign(kids=t[KIDS].sum(axis=1))
    share = t.groupby("county")[["kids", "Grand Total"]].sum().pipe(lambda g: g.kids / g["Grand Total"])
    d = other.merge(t[["month", "county", "kids"]], on=["month", "county"], how="left")
    d["filled"] = d.kids.isna()
    d["kids"] = d.kids.fillna(d.people * d.county.map(share)).round(1)
    assert len(d) == 67 * d.month.nunique() and d.kids.notna().all()
    return d


def places():
    z = zipfile.ZipFile(RAW / "gaz.zip")
    g = pd.read_csv(z.open(z.namelist()[0]), sep="\t", dtype={"GEOID": str})
    g.columns = g.columns.str.strip()
    g = g[g.USPS == "PA"].assign(county=lambda d: d.NAME.str.replace(" County", ""))
    return g[["GEOID", "county", "ALAND_SQMI"]].rename(columns={"GEOID": "fips"})


def eligible(target=None):
    """Census has no county count of WIC-eligible children. Take each county's young children by income band,
    multiply by the statewide chance that a child in that band qualifies (through income, SNAP or Medicaid),
    then scale so the counties add up to the statewide survey estimate."""
    z = zipfile.ZipFile(RAWDIR / "pums" / "csv_ppa.zip")
    p = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))), usecols=["SERIALNO", "AGEP", "HINS4", "PWGTP", "POVPIP", "PUMA"], dtype={"SERIALNO": str})
    z = zipfile.ZipFile(RAWDIR / "pums" / "csv_hpa.zip")
    h = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(".csv"))), usecols=["SERIALNO", "TYPEHUGQ", "NP", "HINCP", "ADJINC", "FS"], dtype={"SERIALNO": str})
    k = p[p.AGEP < 5].merge(h[(h.TYPEHUGQ == 1) & (h.NP > 0)], on="SERIALNO")
    limit = np.ceil((1.85 * (15960 + 5680 * (k.NP - 1))).round(6))
    k["ok"] = (k.HINCP * k.ADJINC / 1e6 * inflation() <= limit) | (k.HINS4 == 1).groupby(k.SERIALNO).transform("any") | (k.FS == 1)
    k["band"] = pd.cut(k.POVPIP.fillna(0).clip(upper=501), BANDS, right=False, labels=False)
    chance = k.groupby("band").apply(lambda g: np.average(g.ok, weights=g.PWGTP), include_groups=False).reindex(range(12)).interpolate(limit_direction="both").to_numpy()
    acs = pd.read_csv(RAW / "b17024.dat", sep="|", dtype={"GEO_ID": str})
    acs = acs[acs.GEO_ID.str.startswith("0500000US42")]
    counts = acs[[f"B17024_E{i:03d}" for i in range(3, 15)]].to_numpy(float) * 5 / 6      # the table covers ages 0 to 5
    error = acs[[f"B17024_M{i:03d}" for i in range(3, 15)]].clip(lower=0).to_numpy(float) * 5 / 6 / 1.645
    total = float(k.PWGTP[k.ok].sum())
    raw = counts @ chance
    scale = total / raw.sum()
    out = pd.DataFrame({"fips": acs.GEO_ID.str[-5:], "eligible": raw * scale, "eligible_se": np.sqrt((error ** 2) @ (chance ** 2)) * scale, "young_children": counts.sum(1)})
    return out, k, scale


def check_against_survey(est, k):
    """Some counties are made of whole survey areas, so their direct survey estimate can be compared."""
    c = pd.read_csv(RAW / "tract_puma.txt", dtype=str, encoding="utf-8-sig")
    c = c[c.STATEFP == "42"].assign(fips=lambda d: d.STATEFP + d.COUNTYFP)[["fips", "PUMA5CE"]].drop_duplicates()
    single = c.groupby("PUMA5CE").fips.transform("nunique") == 1
    whole = c[single.groupby(c.fips).transform("all")]
    direct = k[k.ok].assign(PUMA5CE=lambda d: d.PUMA.astype(int).astype(str).str.zfill(5)).merge(whole, on="PUMA5CE").groupby("fips").PWGTP.sum()
    j = est.set_index("fips").join(direct.rename("direct"), how="inner")
    return j.reset_index()[["fips", "eligible", "direct"]]


def choose(gain, rural, pick, min_rural):
    """Integer program: pick counties that reach the most unenrolled children, with a minimum number of rural ones."""
    n = len(gain)
    r = milp(-np.asarray(gain), integrality=np.ones(n), bounds=Bounds(0, 1),
             constraints=LinearConstraint(np.vstack([np.ones(n), np.asarray(rural, float)]), [0, min_rural], [pick, n]))
    assert r.success
    return r.x > .5


def main(draws=2000, seed=5):
    OUT.mkdir(exist_ok=True)
    t, other = enrollment()
    est, k, scale = eligible()
    full = complete(t, other)
    now = full[full.month.between(pd.Period("2025-10", "M"), pd.Period("2026-09", "M"))].groupby("county").kids.mean()
    d = places().merge(est, on="fips").merge(now.rename("enrolled").reset_index(), on="county", how="left")
    pop = pd.read_csv(ROOT / "data/study/county_panel.csv", dtype={"fips": str}).query("year==2024")[["fips", "population"]]
    d = d.merge(pop, on="fips")
    assert len(d) == 67 and d.notna().all().all()
    density = d.population.sum() / d.ALAND_SQMI.sum()
    d["rural"] = d.population / d.ALAND_SQMI < density   # Center for Rural Pennsylvania's rule: below the state average
    d["rate"], d["not_enrolled"] = d.enrolled / d.eligible, (d.eligible - d.enrolled).clip(lower=0)
    rng = np.random.default_rng(seed)
    e = rng.normal(d.eligible, d.eligible_se, (draws, 67)).clip(1)
    d["rate_low"], d["rate_high"] = np.quantile(d.enrolled.to_numpy() / e, [.025, .975], axis=0)
    plan = choose(d.not_enrolled, d.rural, 12, 4)
    d["picked"] = plan
    gaps = (e - d.enrolled.to_numpy()).clip(0)
    d["picked_often"] = np.mean([choose(g, d.rural, 12, 4) for g in gaps[:400]], axis=0)
    biggest = d.population.rank(ascending=False) <= 12
    v = check_against_survey(est, k)
    m = t.merge(other, on=["month", "county"])
    usda = pd.read_sql("SELECT month, value FROM wic_month WHERE state='Pennsylvania' AND measure='participants'", __import__("sqlite3").connect(ROOT / "data/warehouse.db")).set_index("month").value
    ours = full.groupby(full.month.astype(str)).people.sum()
    both = pd.concat([ours, usda], axis=1, join="inner")
    s = {"months": int(t.month.nunique()), "rows": len(full), "filled_rows": int(full.filled.sum()), "counties": int(full.county.nunique()),
         "types_add_up": int((t[TYPES[:-1]].sum(axis=1) == t["Grand Total"]).sum()), "pdfs_agree": int((m["Grand Total"] == m.people).sum()), "pdfs_compared": len(m),
         "usda_biggest_gap_percent": float((both.iloc[:, 0] / both.iloc[:, 1] - 1).abs().max() * 100), "usda_months": len(both),
         "scale": scale, "survey_check": {"counties": len(v), "correlation": float(np.corrcoef(v.eligible, v.direct)[0, 1]), "average_miss_percent": float((v.eligible / v.direct - 1).abs().mean() * 100)},
         "rural_counties": int(d.rural.sum()), "plan": d[plan].sort_values("not_enrolled", ascending=False).county.tolist(),
         "plan_share": float(d.not_enrolled[plan].sum() / d.not_enrolled.sum()), "plan_children": float(d.not_enrolled[plan].sum()), "biggest_share": float(d.not_enrolled[biggest].sum() / d.not_enrolled.sum()),
         "biggest_rural": int((biggest & d.rural).sum()), "steady_picks": int((d.picked_often[plan] >= .9).sum())}
    d.round(4).to_csv(OUT / "counties.csv", index=False)
    full.assign(month=full.month.astype(str)).to_csv(OUT / "enrollment.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(s, indent=1))
    return d, s, full


if __name__ == "__main__":
    d, s, t = main()
    print(json.dumps(s, indent=1)); print(d.sort_values("rate")[["county", "eligible", "eligible_se", "enrolled", "rate", "rate_low", "rate_high", "not_enrolled", "rural", "picked", "picked_often"]].round(2).to_string())
