-- TradeOS Futures: Orders, Positions, Brackets
CREATE TABLE IF NOT EXISTS trade_decisions (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES daily_sessions(id),
    setup_id TEXT NOT NULL,
    decision_type TEXT NOT NULL,
    instrument_root TEXT,
    contract_symbol TEXT,
    side TEXT,
    trigger_price NUMERIC(12,4),
    trigger_condition TEXT,
    risk_check_result JSONB,
    sizing JSONB,
    rationale TEXT,
    market_state_snapshot_id INTEGER,
    playbook_id INTEGER,
    skip_reason TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES daily_sessions(id),
    decision_id INTEGER NOT NULL REFERENCES trade_decisions(id),
    client_order_id TEXT NOT NULL UNIQUE,
    instrument_root TEXT NOT NULL,
    contract_symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    qty INTEGER NOT NULL,
    order_intent TEXT NOT NULL DEFAULT 'market',
    broker_order_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending_submit',
    filled_price NUMERIC(12,4),
    filled_qty INTEGER,
    filled_at TIMESTAMPTZ,
    reject_reason TEXT,
    attempt_number INTEGER DEFAULT 1,
    parent_order_id INTEGER REFERENCES orders(id),
    bracket_group_id TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS positions (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES daily_sessions(id),
    instrument_root TEXT NOT NULL,
    contract_symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    remaining_quantity INTEGER NOT NULL,
    avg_entry_price NUMERIC(12,4),
    avg_exit_price NUMERIC(12,4),
    entry_order_id INTEGER REFERENCES orders(id),
    exit_order_id INTEGER REFERENCES orders(id),
    entry_time TIMESTAMPTZ,
    exit_time TIMESTAMPTZ,
    exit_reason TEXT,
    realized_pnl NUMERIC(12,2),
    realized_pnl_ticks INTEGER,
    unrealized_pnl NUMERIC(12,2),
    commission_estimate NUMERIC(10,2),
    commission_actual NUMERIC(10,2),
    initial_stop_ticks INTEGER,
    initial_target_ticks INTEGER,
    bracket_group_id TEXT,
    playbook_id INTEGER,
    experiment_id INTEGER,
    session_tag TEXT,
    process_grade TEXT,
    trade_review TEXT,
    exit_config JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bracket_groups (
    id TEXT PRIMARY KEY,
    position_id INTEGER REFERENCES positions(id),
    entry_order_id INTEGER REFERENCES orders(id),
    stop_order_id INTEGER REFERENCES orders(id),
    target_order_id INTEGER REFERENCES orders(id),
    state TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reconciliation_snapshots (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES daily_sessions(id),
    snapshot_time TIMESTAMPTZ DEFAULT NOW(),
    broker_positions JSONB,
    local_positions JSONB,
    mismatches JSONB,
    status TEXT NOT NULL DEFAULT 'matched',
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_decisions_session ON trade_decisions(session_id);
CREATE INDEX IF NOT EXISTS idx_orders_session ON orders(session_id);
CREATE INDEX IF NOT EXISTS idx_orders_client_id ON orders(client_order_id);
CREATE INDEX IF NOT EXISTS idx_positions_session ON positions(session_id);
CREATE INDEX IF NOT EXISTS idx_positions_open ON positions(exit_time) WHERE exit_time IS NULL;
