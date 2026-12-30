"""Fill site/template.html with the saved results. Run: python site/build.py"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
read = lambda p: json.loads((ROOT / "data" / p).read_text())
cost, study, links = read("cost/results.json"), read("study/results.json"), read("links/summary.json")
curve = pd.read_csv(ROOT / "data/cost/income_curve.csv")
states = pd.read_csv(ROOT / "data/states/wic_states_auto.csv")
nat = pd.read_csv(ROOT / "data/national/states.csv")
cover = pd.read_csv(ROOT / "data/usda_coverage_2023.csv")
rec = pd.read_csv(ROOT / "data/cost/reconcile.csv")
ok = rec[(rec.state == "Oklahoma") & (rec.fiscal_year == 2025)].iloc[0]
bt = pd.read_csv(ROOT / "data/study/backtest.csv")
county = pd.read_csv(ROOT / "data/county/counties.csv", dtype={"fips": str})
shapes = read("county/shapes.json")
data = {
    "county": county[["fips", "county", "eligible", "enrolled", "rate", "rate_low", "rate_high", "not_enrolled", "rural"]].round(3).to_dict("records"),
    "shapes": shapes, "countySummary": read("county/summary.json"),
    "cost": cost, "study": study, "links": links,
    "file": read("on_file/summary.json"),
    "curve": curve[curve.state == "Pennsylvania"][["income_over_limit", "children"]].round(2).values.tolist(),
    "states": states.set_index("state").result.to_dict(), "summary": read("national/summary.json"),
    "national": nat[["state", "name", "rate", "rate_se", "usda_rate", "missing"]].to_dict("records"), "cover": cover.values.tolist(),
    "oklahoma": {"monthly": ok.from_months, "yearly": ok.published, "programs": int(ok.tribal_programs)},
}
page = (ROOT / "site/template.html").read_text().replace("/*DATA*/null", json.dumps(data, default=float).replace("</", "<\\/"))
(ROOT / "site/index.html").write_text(page)
print("site/index.html", len(page) // 1024, "KB")
