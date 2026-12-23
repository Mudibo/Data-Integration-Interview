ALTER TABLE runs
    ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX ix_runs_is_demo_created_at
    ON runs (is_demo, created_at DESC);
