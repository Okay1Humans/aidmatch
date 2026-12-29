-- Each county's SNAP change since 2019, its rank, and its worst single year.
WITH yearly AS (
  SELECT county, year, snap, 100.0 * snap / LAG(snap) OVER (PARTITION BY fips ORDER BY year) - 100 AS change,
         FIRST_VALUE(snap) OVER (PARTITION BY fips ORDER BY year DESC) AS latest,
         MAX(CASE WHEN year = 2019 THEN snap END) OVER (PARTITION BY fips) AS in_2019
  FROM county_year)
SELECT county, latest, 100.0 * latest / in_2019 - 100 AS percent_since_2019,
       RANK() OVER (ORDER BY 1.0 * latest / in_2019 DESC) AS position, MIN(change) AS worst_year
FROM yearly GROUP BY county ORDER BY position;
