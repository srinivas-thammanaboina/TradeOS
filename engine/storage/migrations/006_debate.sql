-- TradeOS: Debate Engine
CREATE TABLE IF NOT EXISTS debate_items (
    id SERIAL PRIMARY KEY,
    session_date DATE NOT NULL,
    proposal TEXT NOT NULL,
    supporting_evidence TEXT,
    bot_confidence TEXT DEFAULT 'medium',
    priority_score NUMERIC(5,2),
    source TEXT NOT NULL DEFAULT 'bot_retrospection',
    status TEXT NOT NULL DEFAULT 'open',
    trader_response TEXT,
    trader_notes TEXT,
    bot_rebuttal TEXT,
    rule_id INTEGER REFERENCES rules(id),
    reopen_eligible_after_session INTEGER,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_debate_status ON debate_items(status);
CREATE INDEX IF NOT EXISTS idx_debate_date ON debate_items(session_date);
