-- How many children under 5 live in homes that earn too much for last year's WIC limit but not this year's?
-- Standard error uses the Census replicate-weight formula: sqrt(4/80 * sum((replicate - estimate)^2)).
WITH groups AS (
  SELECT child_id, state, weight, 'eligible' AS measure FROM child_status WHERE under_new_limit OR auto_qualified
  UNION ALL SELECT child_id, state, weight, 'in the gap' FROM child_status WHERE in_gap
  UNION ALL SELECT child_id, state, weight, 'in the gap, not auto-qualified' FROM child_status WHERE in_gap AND NOT auto_qualified
), point AS (
  SELECT state, measure, SUM(weight) AS estimate, COUNT(*) AS sample FROM groups GROUP BY state, measure
), replicate AS (
  SELECT g.state, g.measure, w.replicate, SUM(w.weight) AS value
  FROM groups g JOIN child_weight w USING(child_id) GROUP BY g.state, g.measure, w.replicate
)
SELECT p.state, p.measure, p.sample, p.estimate,
       SQRT(4.0 / 80 * SUM((r.value - p.estimate) * (r.value - p.estimate))) AS standard_error
FROM point p JOIN replicate r USING(state, measure)
GROUP BY p.state, p.measure ORDER BY p.state, p.estimate DESC;
