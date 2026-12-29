-- Warehouse for the cost study. Rebuilt from raw files by `python -m aidmatch.warehouse`.
DROP VIEW IF EXISTS child_status;
DROP TABLE IF EXISTS child_weight; DROP TABLE IF EXISTS child; DROP TABLE IF EXISTS household;
DROP TABLE IF EXISTS income_limit; DROP TABLE IF EXISTS wic_month; DROP TABLE IF EXISTS wic_year;
DROP TABLE IF EXISTS county_year; DROP TABLE IF EXISTS link_check; DROP TABLE IF EXISTS snap_month;

CREATE TABLE household(                         -- Census ACS 2024 microdata: occupied homes with a child under 5
  serialno TEXT PRIMARY KEY, state TEXT NOT NULL, people INTEGER NOT NULL,
  income_2024 REAL NOT NULL, income_2026 REAL NOT NULL, on_snap INTEGER NOT NULL);
CREATE TABLE child(
  child_id INTEGER PRIMARY KEY, serialno TEXT NOT NULL REFERENCES household, age INTEGER NOT NULL CHECK(age < 5),
  on_medicaid INTEGER NOT NULL, weight REAL NOT NULL);
CREATE TABLE child_weight(                      -- the 80 replicate weights Census publishes to measure sampling error
  child_id INTEGER NOT NULL REFERENCES child, replicate INTEGER NOT NULL, weight REAL NOT NULL,
  PRIMARY KEY(child_id, replicate)) WITHOUT ROWID;
CREATE TABLE income_limit(guideline_year INTEGER, people INTEGER, yearly REAL NOT NULL, PRIMARY KEY(guideline_year, people));
CREATE TABLE wic_month(state TEXT, month TEXT, measure TEXT, value REAL, PRIMARY KEY(state, month, measure));
CREATE TABLE wic_year(state TEXT, fiscal_year INTEGER, measure TEXT, value REAL, PRIMARY KEY(state, fiscal_year, measure));
CREATE TABLE county_year(fips TEXT, county TEXT, year INTEGER, snap REAL, poverty REAL, poverty_rate REAL, unemployment REAL,
  PRIMARY KEY(fips, year));
CREATE TABLE snap_month(month TEXT PRIMARY KEY, persons INTEGER NOT NULL);
CREATE TABLE link_check(group_id INTEGER, url TEXT, status TEXT, is_government INTEGER, PRIMARY KEY(group_id, url));

CREATE VIEW child_status AS
SELECT c.child_id, h.state, c.weight, h.people, h.income_2026,
       old.yearly AS old_limit, new.yearly AS new_limit,
       h.income_2026 <= new.yearly                              AS under_new_limit,
       h.income_2026 > old.yearly AND h.income_2026 <= new.yearly AS in_gap,
       -- SNAP or a young child's Medicaid already qualifies the family, whatever the income table says.
       h.on_snap = 1 OR MAX(c.on_medicaid) OVER (PARTITION BY c.serialno) = 1 AS auto_qualified
FROM child c JOIN household h USING(serialno)
JOIN income_limit old ON old.guideline_year = 2025 AND old.people = h.people
JOIN income_limit new ON new.guideline_year = 2026 AND new.people = h.people;
