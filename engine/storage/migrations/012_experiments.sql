-- TradeOS: Experiments and Phase Readiness
CREATE TABLE IF NOT EXISTS experiments (
    id SERIAL PRIMARY KEY,
    experiment_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    hypothesis TEXT,
    target_metric TEXT,
    linked_playbook_id INTEGER REFERENCES playbooks(id),
    baseline_definition TEXT,
    success_criteria TEXT,
    stop_criteria TEXT,
    status TEXT NOT NULL DEFAULT 'proposed',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS experiment_runs (
    id SERIAL PRIMARY KEY,
    experiment_id INTEGER NOT NULL REFERENCES experiments(id),
    run_start DATE NOT NULL,
    run_end DATE,
    sample_count INTEGER DEFAULT 0,
    result_json JSONB,
    status TEXT NOT NULL DEFAULT 'running',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS experiment_observations (
    id SERIAL PRIMARY KEY,
    experiment_id INTEGER NOT NULL REFERENCES experiments(id),
    session_id INTEGER REFERENCES daily_sessions(id),
    observation_json JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS phase_readiness_scores (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES daily_sessions(id),
    phase_candidate TEXT NOT NULL,
    plan_accuracy_score NUMERIC(5,4),
    execution_reliability_score NUMERIC(5,4),
    risk_discipline_score NUMERIC(5,4),
    slippage_score NUMERIC(5,4),
    system_health_score NUMERIC(5,4),
    overall_score NUMERIC(5,4),
    computed_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_experiments_status ON experiments(status);
CREATE INDEX IF NOT EXISTS idx_readiness_session ON phase_readiness_scores(session_id);
