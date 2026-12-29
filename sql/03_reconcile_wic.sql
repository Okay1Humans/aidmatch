-- USDA publishes WIC participation twice: month by month, and as a yearly average.
-- The two disagree by up to 26% for some states. The cause: the yearly state rows include tribal
-- programs ("Cherokee Nation, OK"), while the monthly state rows do not. Adding them back closes the gap.
WITH codes(state, code) AS (VALUES ('Arizona','AZ'),('Colorado','CO'),('Maine','ME'),('Mississippi','MS'),('Nebraska','NE'),
  ('Nevada','NV'),('New Mexico','NM'),('North Carolina','NC'),('North Dakota','ND'),('Oklahoma','OK'),('South Dakota','SD'),('Wyoming','WY')),
monthly AS (
  SELECT state, CAST(substr(month,1,4) AS INTEGER) + (CAST(substr(month,6,2) AS INTEGER) >= 10) AS fiscal_year, AVG(value) AS people
  FROM wic_month WHERE measure = 'participants' GROUP BY 1, 2),
tribal AS (
  SELECT c.state, m.fiscal_year, SUM(m.people) AS people, COUNT(*) AS programs
  FROM monthly m JOIN codes c ON m.state LIKE '%, ' || c.code GROUP BY 1, 2)
SELECT m.state, m.fiscal_year, m.people AS from_months, y.value AS published,
       100.0 * (m.people - y.value) / y.value AS percent_apart,
       COALESCE(t.programs, 0) AS tribal_programs,
       100.0 * (m.people + COALESCE(t.people, 0) - y.value) / y.value AS percent_apart_after_fix
FROM monthly m JOIN wic_year y ON y.state = m.state AND y.fiscal_year = m.fiscal_year AND y.measure = 'participants'
LEFT JOIN tribal t ON t.state = m.state AND t.fiscal_year = m.fiscal_year
ORDER BY ABS(percent_apart) DESC;
