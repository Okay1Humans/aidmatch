CREATE TABLE IF NOT EXISTS programs(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT, level TEXT, agency TEXT, info_url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY, started_at TEXT NOT NULL);
-- One row per program per run: what the page did when we asked for it.
CREATE TABLE IF NOT EXISTS checks(
  run_id INTEGER REFERENCES runs(id), program_id TEXT REFERENCES programs(id),
  status TEXT NOT NULL, http_code INTEGER, final_url TEXT, text_hash TEXT, text TEXT,
  PRIMARY KEY(run_id, program_id));
-- Income limits read off official pages. Never typed in by hand.
CREATE TABLE IF NOT EXISTS income_limits(
  run_id INTEGER REFERENCES runs(id), source TEXT, household_size INTEGER, amount REAL, period TEXT,
  PRIMARY KEY(run_id, source, household_size));
CREATE TABLE IF NOT EXISTS findings(
  id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs(id), program_id TEXT REFERENCES programs(id),
  severity TEXT CHECK(severity IN ('problem','review','note')), kind TEXT, message TEXT, evidence TEXT);
CREATE INDEX IF NOT EXISTS findings_run ON findings(run_id);
