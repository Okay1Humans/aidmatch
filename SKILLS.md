# Where each skill is used

| Job requirement | What the project does | Where |
|---|---|---|
| Collect, validate and organize data from multiple sources | Combines Census, USDA, labor, HHS and state data, plus 1,117 web links | `aidmatch/get_data.py`, `aidmatch/warehouse.py` |
| Resolve discrepancies across datasets | Found USDA's two WIC counts up to 26% apart, traced it to tribal programs, and fixed all 24 mismatches | `sql/03_reconcile_wic.sql`, `data/cost/quality.csv` |
| Statistical methods and predictive modeling | Survey estimates with error, regression, forecasts tested on past years | `aidmatch/cost.py`, `aidmatch/study.py` |
| Inform decisions | Four recommendations, each with its size; a planning target of 37,000 more children | `site/action.html` |
| Reports, dashboards, visualizations | Six-page report with custom charts, and a list checker with downloadable reports | `site/`, `app.py` |
| Maintain and improve data systems | 68 automated tests; page checks that store each run and flag changes | `tests/`, `aidmatch/monitor.py` |
| Databases, data management, infrastructure | Nine-table SQL database with keys, rules and a view | `sql/01_schema.sql` |
| Large datasets and scalability | 3.4 million Census records from 102 files, reduced state by state | `aidmatch/national.py` |
| Optimization | Integer program that picks pilot counties under a rural rule | `choose()` in `aidmatch/county.py` |
| Estimating for small areas | Eligible children in each of 67 counties, scaled to the state survey total | `eligible()` in `aidmatch/county.py` |
| Getting data out of messy files | 72 pages of state PDFs turned into 4,824 checked records, within 0.004% of USDA's totals | `enrollment()` in `aidmatch/county.py` |
| Machine learning, tested fairly | Ridge and boosted trees chosen on one year, judged on the next, then on new data; they failed and were dropped | `aidmatch/forecast.py` |
| Experiment design (A/B testing) | Sizes a randomized trial of two outreach messages, then checks it with 20,000 simulated trials | `families_needed()` and `rejects()` in `aidmatch/on_file.py` |
| Probability with incomplete data | Works out the fewest children who could be on Medicaid or SNAP but not in WIC, without matched records | `analyze()` in `aidmatch/on_file.py` |
| Checking accuracy | National estimates compared with USDA's rates for 51 programs | `analyze()` in `aidmatch/national.py` |
| Financial and other complex data | Household incomes, benefit limits and food costs from 7,337 survey records with 80 weights each | `aidmatch/warehouse.py` |
| Probability and financial modeling | Simulates benefits at stake 40,000 times and shows what drives the uncertainty | `simulate()` in `aidmatch/cost.py` |
| Distributions | Compares lognormal, gamma and smoothed income curves | `smooth_gap()` in `aidmatch/cost.py` |
| Statistical testing | Shuffle test and chi-square test on broken links | `link_test()` in `aidmatch/cost.py` |
| Regression | County and year effects, with errors grouped by county | `county_effect()` in `aidmatch/cost.py` |
| NumPy | Simulation, resampling, smoothing | `aidmatch/cost.py`, `aidmatch/link_study.py` |
| R | Repeats the main regression and link test; answers match Python | `r/check.R`, `data/cost/r_check.txt` |
| SQL queries and extracts | Joins, window functions, and survey error calculated in SQL | `sql/02` to `sql/05` |

**Not covered:** JMP, Weka and MATLAB. JMP isn't free and wasn't used. `data/cost/for_r_county.csv` opens in JMP if a school license becomes available.
