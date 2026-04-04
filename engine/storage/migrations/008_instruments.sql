-- TradeOS Futures: Instrument Specs and Contract Lifecycle
CREATE TABLE IF NOT EXISTS instrument_specs (
    id SERIAL PRIMARY KEY,
    symbol_root TEXT NOT NULL UNIQUE,
    display_name TEXT,
    exchange TEXT DEFAULT 'CME',
    product_group TEXT DEFAULT 'equity_index',
    point_value NUMERIC(10,2) NOT NULL,
    tick_size NUMERIC(10,4) NOT NULL,
    tick_value NUMERIC(10,4) NOT NULL,
    currency TEXT DEFAULT 'USD',
    rth_open TIME,
    rth_close TIME,
    globex_open TIME,
    globex_close TIME,
    expiry_cycle TEXT DEFAULT 'quarterly',
    rollover_convention TEXT DEFAULT 'volume_crossover',
    max_size_student INTEGER DEFAULT 2,
    max_size_apprentice INTEGER DEFAULT 5,
    max_size_autonomous INTEGER DEFAULT 10,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contract_lifecycle_events (
    id SERIAL PRIMARY KEY,
    instrument_root TEXT NOT NULL,
    front_contract TEXT NOT NULL,
    next_contract TEXT,
    rollover_date DATE,
    event_type TEXT NOT NULL DEFAULT 'rollover',
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_contract_events_root ON contract_lifecycle_events(instrument_root);
