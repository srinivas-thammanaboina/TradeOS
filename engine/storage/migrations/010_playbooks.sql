-- TradeOS Futures: Playbook Registry
CREATE TABLE IF NOT EXISTS playbooks (
    id SERIAL PRIMARY KEY,
    playbook_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    description TEXT,
    allowed_instruments JSONB,
    valid_regimes JSONB,
    invalid_regimes JSONB,
    valid_session_windows JSONB,
    invalid_event_windows JSONB,
    default_stop_model JSONB,
    default_target_model JSONB,
    default_partial_logic JSONB,
    expected_hold_time TEXT,
    expected_mae_ticks INTEGER,
    expected_mfe_ticks INTEGER,
    max_daily_attempts INTEGER DEFAULT 3,
    min_sample_for_promotion INTEGER DEFAULT 30,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS playbook_versions (
    id SERIAL PRIMARY KEY,
    playbook_id INTEGER NOT NULL REFERENCES playbooks(id),
    version INTEGER NOT NULL DEFAULT 1,
    logic_summary TEXT,
    entry_rules_json JSONB,
    exit_rules_json JSONB,
    sizing_policy_json JSONB,
    created_by TEXT DEFAULT 'system',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS playbook_stats_daily (
    id SERIAL PRIMARY KEY,
    playbook_id INTEGER NOT NULL REFERENCES playbooks(id),
    stat_date DATE NOT NULL,
    trades INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    skips INTEGER DEFAULT 0,
    total_pnl NUMERIC(12,2) DEFAULT 0,
    total_pnl_ticks INTEGER DEFAULT 0,
    avg_slippage_ticks NUMERIC(8,2),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS playbook_eligibility_events (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES daily_sessions(id),
    playbook_id INTEGER NOT NULL REFERENCES playbooks(id),
    eligible BOOLEAN NOT NULL,
    reason_codes JSONB,
    market_state_snapshot_id INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_playbooks_code ON playbooks(playbook_code);
CREATE INDEX IF NOT EXISTS idx_playbook_stats_date ON playbook_stats_daily(stat_date);
