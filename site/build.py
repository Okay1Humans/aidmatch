"""Build the report's pages from site/pages and the saved results. Run: python site/build.py"""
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
SITE = ROOT / "site"
# file, menu name, browser title, description for search and link previews
PAGES = [
    ("index", "", "AidMatch: Pennsylvania's WIC page still shows last year's income limits", "About 177,000 eligible Pennsylvania children aren't in WIC. At least 136,000 of them already get Medicaid or SNAP."),
    ("children", "Who's missing", "Who's missing from WIC in Pennsylvania | AidMatch", "Only 44% of eligible Pennsylvania children under 5 are in WIC. Most of the rest already get Medicaid or SNAP."),
    ("counties", "County planner", "County planner | AidMatch", "Pick how many Pennsylvania counties a WIC pilot can cover, and see how many children it would reach."),
    ("states", "All states", "WIC enrollment in every state | AidMatch", "Estimated share of eligible children enrolled in WIC in every state, checked against USDA's rates."),
    ("action", "What to do", "What Pennsylvania could do about it | AidMatch", "What past outreach trials found, and a trial Pennsylvania could run."),
    ("methods", "Methods", "How it was done | AidMatch", "Data sources, methods, checks, limits and what didn't work."),
]


def build():
    (SITE / "data.js").write_text("const D=" + json.dumps(data, default=float) + ";\n")
    layout = (SITE / "layout.html").read_text()
    for i, (name, label, title, about) in enumerate(PAGES):
        menu = "".join(f'<a href="{n}.html"{" aria-current=page" if n == name else ""}>{m}</a>' for n, m, *_ in PAGES[1:])
        after = PAGES[i + 1] if i + 1 < len(PAGES) else None
        fill = {"title": title, "about": about, "path": "" if name == "index" else f"{name}.html", "menu": menu, "body": (SITE / "pages" / f"{name}.html").read_text().strip(),
                "next": f'<div class="w next"><a href="{after[0]}.html">{after[1]}<span>Next page</span></a></div>' if after else ""}
        page = layout
        for key, value in fill.items():
            page = page.replace("{" + key + "}", value)
        (SITE / f"{name}.html").write_text(page)
        print(f"site/{name}.html", len(page) // 1024, "KB")


if __name__ == "__main__":
    build()
