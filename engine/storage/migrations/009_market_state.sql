-- TradeOS Futures: Market State Engine
CREATE TABLE IF NOT EXISTS market_state_snapshots (
    id SERIAL PRIMARY KEY,
    session_id INTEGER REFERENCES daily_sessions(id),
    snapshot_time TIMESTAMPTZ NOT NULL,
    regime TEXT NOT NULL,
    volatility_state TEXT,
    breadth_state TEXT,
    event_state TEXT,
    trend_state TEXT,
    confidence NUMERIC(5,4),
    trade_mode TEXT NOT NULL DEFAULT 'full',
    features_json JSONB,
    reason_codes JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_market_state_session ON market_state_snapshots(session_id);
CREATE INDEX IF NOT EXISTS idx_market_state_time ON market_state_snapshots(snapshot_time);
