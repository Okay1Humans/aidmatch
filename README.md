# AidMatch

Pennsylvania's WIC page still showed last year's income limits on December 29, 2026. This project found that, worked out what it could cost families, and found a larger problem behind it.

## Findings

- The old table gives a wrong answer for about **1,800 children** under 5 (95% interval 1,500 to 2,200).
- About **177,000 eligible Pennsylvania children** aren't in WIC at all (162,000 to 191,000).
- At least **136,000 of those 177,000** already get Medicaid or SNAP (121,000 to 152,000; 106,000 in the worst case for how the survey counts CHIP), so the state already has a record of them.
- Pennsylvania's WIC office says it already contacts those families. Past trials of texting raised enrollment by 1.8 points at most, so the report includes a trial design to find what works better.
- Nationally, about **3.9 million** eligible children under 5 aren't enrolled, from 3.4 million Census records covering every state. Pennsylvania's rate is the fourth lowest (second to twelfth, allowing for survey error).
- These rates differ from USDA's official 2023 rates by 4.5 points on average across 51 programs.
- Pennsylvania enrolls 67.5% of eligible babies but 16.2% of 4-year-olds, and trails the country at every age (USDA, 2023).
- Matching the national rate at each age would add about **37,000 children** and $33 million a year in food.
- Twelve of Pennsylvania's 67 counties, four of them rural, hold **56%** of the children who qualify but aren't enrolled. The report has a planner for trying other combinations.
- Connecticut's limits were out of date too. 41 states were current, and 8 couldn't be read.

**[Read the report](https://okay1humans.github.io/aidmatch/)**, or open `site/index.html`. [SKILLS.md](SKILLS.md) shows where each method is used.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m aidmatch.get_data       # download public data, about 300 MB
.venv/bin/python -m aidmatch.study          # county SNAP forecasts
.venv/bin/python -m aidmatch.cost           # build the database and run the analysis
.venv/bin/python -m aidmatch.national fetch   # every state's Census files, about 850 MB, reduced to 56 MB
.venv/bin/python -m aidmatch.national       # national estimate
.venv/bin/python -m aidmatch.county         # county estimates and pilot planner
.venv/bin/python -m aidmatch.on_file        # children already on Medicaid or SNAP, and the trial design
.venv/bin/python -m aidmatch.forecast       # forecasting tests
.venv/bin/python site/build.py              # rebuild the report
.venv/bin/python -m pytest
.venv/bin/streamlit run app.py              # check a resource list for errors
```

To check official pages again: `python -m aidmatch.monitor` (22 programs), `python -m aidmatch.states` (every state's WIC limits), and `python -m aidmatch.link_study find`, then `check`, then `summary`.

To repeat the R check: `cd r && npm install && npm run check`. It uses webR, so R doesn't need to be installed.

## What to know before using the numbers

- Census records are from 2024, with incomes raised 7.1% for inflation. Enrollment is from 2026.
- Census asks about yearly income. WIC can use current income, and its idea of a family isn't always a household.
- Only 23 surveyed children fall between the two tables, so the 1,800 comes from a smoothed income curve. Counting them directly gives 2,000 with a standard error of 570.
- Coverage depends on who counts as eligible. This project counts families who qualify through Medicaid or SNAP, as USDA does. A state advocacy fact sheet reports 58% from a state count whose method isn't explained.
- The 136,000 is a minimum from adding and subtracting totals, not matched records. USDA advises states to match records before making policy.
- The state outreach list comes from a CBPP survey (May 2026), and trial results from CBPP and Benefits Data Trust (2021).
- County estimates combine local income data with statewide odds. In 20 checkable counties they correlate 0.99 with direct survey estimates but differ by 24% on average.
- The WIC forecasting model did not hold up on a second test and isn't used.
- Nobody knows how many parents were put off by the old table, so the report gives what-if amounts.
- The 37,000 is a target, not a forecast.
- The groups whose links were checked were chosen by hand.
- An automated check can be wrong. Open a page yourself before reporting it.
- No organization uses this yet.

## Credit

By Anna Lin. Code, analysis and text were produced with an AI assistant, Claude.
