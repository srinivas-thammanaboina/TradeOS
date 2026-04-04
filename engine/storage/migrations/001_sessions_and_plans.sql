-- TradeOS Futures: Sessions and Plans
CREATE TABLE IF NOT EXISTS daily_sessions (
    id SERIAL PRIMARY KEY,
    session_date DATE NOT NULL UNIQUE,
    phase TEXT NOT NULL DEFAULT 'student',
    market_type TEXT NOT NULL DEFAULT 'full_day',
    plan_id INTEGER,
    session_pnl NUMERIC(12,2) DEFAULT 0.00,
    session_pnl_ticks INTEGER DEFAULT 0,
    win_count INTEGER DEFAULT 0,
    loss_count INTEGER DEFAULT 0,
    skip_count INTEGER DEFAULT 0,
    halted BOOLEAN DEFAULT FALSE,
    halt_reason TEXT,
    regime_tag TEXT,
    trade_mode TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    closed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS plans (
    id SERIAL PRIMARY KEY,
    session_date DATE NOT NULL,
    version INTEGER DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft',
    generated_by TEXT NOT NULL DEFAULT 'trader',
    phase TEXT,
    plan_json JSONB NOT NULL DEFAULT '{}',
    feedback TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    approved_at TIMESTAMPTZ,
    rejected_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS plan_approval_events (
    id SERIAL PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    event_type TEXT NOT NULL,
    result TEXT,
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_plans_session_date ON plans(session_date);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON daily_sessions(session_date);
