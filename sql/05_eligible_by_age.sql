-- Children who appear to qualify for WIC, by age, with survey error.
WITH g AS (SELECT s.child_id, s.state, c.age, s.weight FROM child_status s JOIN child c USING(child_id) WHERE under_new_limit OR auto_qualified),
p AS (SELECT state, age, SUM(weight) AS estimate, COUNT(*) AS sample FROM g GROUP BY 1, 2),
r AS (SELECT g.state, g.age, w.replicate, SUM(w.weight) AS value FROM g JOIN child_weight w USING(child_id) GROUP BY 1, 2, 3)
SELECT p.state, p.age, p.sample, p.estimate, SQRT(4.0 / 80 * SUM((r.value - p.estimate) * (r.value - p.estimate))) AS standard_error
FROM p JOIN r USING(state, age) GROUP BY p.state, p.age ORDER BY 1, 2;
