-- TradeOS: Operator Actions (Immutable Audit Trail)
CREATE TABLE IF NOT EXISTS operator_actions (
    id SERIAL PRIMARY KEY,
    action_type TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id INTEGER,
    details JSONB,
    operator TEXT NOT NULL DEFAULT 'trader',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_operator_actions_type ON operator_actions(action_type);
CREATE INDEX IF NOT EXISTS idx_operator_actions_created ON operator_actions(created_at);
