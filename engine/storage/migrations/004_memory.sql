-- TradeOS: Pattern Memory
CREATE TABLE IF NOT EXISTS pattern_sessions (
    id SERIAL PRIMARY KEY,
    session_date DATE NOT NULL UNIQUE,
    regime_tag TEXT,
    recency_weight NUMERIC(5,4) DEFAULT 1.0,
    regime_weight NUMERIC(5,4) DEFAULT 1.0,
    embedding_text TEXT,
    outcomes_json JSONB,
    lessons TEXT,
    plan_accuracy_score NUMERIC(5,4),
    session_pnl NUMERIC(12,2),
    session_pnl_pct NUMERIC(8,4),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pattern_sessions_date ON pattern_sessions(session_date);
