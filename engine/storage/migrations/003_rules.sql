-- TradeOS: Rules and Rule Events
CREATE TABLE IF NOT EXISTS rules (
    id SERIAL PRIMARY KEY,
    rule_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'hypothesis',
    source TEXT NOT NULL DEFAULT 'bot_retrospection',
    debate_item_id INTEGER,
    evidence JSONB,
    sessions_active INTEGER DEFAULT 0,
    win_rate NUMERIC(5,4),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    promoted_at TIMESTAMPTZ,
    rejected_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS rule_events (
    id SERIAL PRIMARY KEY,
    rule_id INTEGER NOT NULL REFERENCES rules(id),
    event_type TEXT NOT NULL,
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rules_status ON rules(status);
