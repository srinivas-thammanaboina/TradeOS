-- TradeOS Futures: Risk Budgets, Execution Quality, Anomalies
CREATE TABLE IF NOT EXISTS risk_budgets (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES daily_sessions(id),
    session_budget_total NUMERIC(12,2) NOT NULL,
    session_budget_remaining NUMERIC(12,2) NOT NULL,
    budget_mode TEXT NOT NULL DEFAULT 'normal',
    max_loss_per_trade NUMERIC(12,2),
    inputs_json JSONB,
    computed_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS risk_allocations (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES daily_sessions(id),
    decision_id INTEGER REFERENCES trade_decisions(id),
    playbook_id INTEGER REFERENCES playbooks(id),
    allocation_decision TEXT NOT NULL,
    allocated_qty INTEGER,
    max_loss_dollars NUMERIC(12,2),
    reason TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS execution_quality (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES daily_sessions(id),
    decision_id INTEGER REFERENCES trade_decisions(id),
    order_id INTEGER REFERENCES orders(id),
    instrument_root TEXT NOT NULL,
    contract_symbol TEXT NOT NULL,
    spread_at_decision NUMERIC(10,4),
    spread_at_fill NUMERIC(10,4),
    mid_at_decision NUMERIC(12,4),
    fill_price NUMERIC(12,4),
    slippage_ticks INTEGER,
    fill_latency_ms INTEGER,
    adverse_excursion_30s_ticks INTEGER,
    quality_grade TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS anomaly_events (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES daily_sessions(id),
    anomaly_type TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'info',
    component TEXT,
    details JSONB,
    resolved BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_exec_quality_session ON execution_quality(session_id);
CREATE INDEX IF NOT EXISTS idx_anomaly_session ON anomaly_events(session_id);
CREATE INDEX IF NOT EXISTS idx_anomaly_severity ON anomaly_events(severity);
