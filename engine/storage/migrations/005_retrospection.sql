-- TradeOS: Retrospection and Reviews
CREATE TABLE IF NOT EXISTS retrospectives (
    id SERIAL PRIMARY KEY,
    session_date DATE NOT NULL,
    review_type TEXT NOT NULL,
    position_id INTEGER,
    content JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_retrospectives_date ON retrospectives(session_date);
CREATE INDEX IF NOT EXISTS idx_retrospectives_type ON retrospectives(review_type);
