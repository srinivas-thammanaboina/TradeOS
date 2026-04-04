# TradeOS Futures — Replay Data Strategy v1

> Replay infrastructure must be defined before market-state and playbook development accelerates. Later phases depend on a named replay mechanism for validation.

---

## Purpose

The replay harness allows:
- Validating market-state classification against labeled historical sessions
- Testing playbook eligibility logic across different regime types
- Verifying execution quality calculations with known fill data
- Running regression tests after engine changes
- Building evidence for phase progression

---

## v1 Replay Source

### Primary: 1-minute OHLCV bars
- Source: IBKR historical data API or stored CSV/Parquet files
- Instruments: MES, MNQ (contract-native symbols)
- Retention: Minimum 6 months of RTH 1-minute bars
- Storage format: Parquet files in `data/replay/` with standardized schema

### Secondary: 1-second bars (where available)
- Used for execution quality testing and slippage simulation
- Source: IBKR or third-party tick data vendor
- Status: **deferred in v1** — 1-minute bars are sufficient for market state and playbook testing

### Tick data
- **Deferred** to v1.1+ — not required for initial market state or playbook validation
- When added, must preserve tick-level timestamps for execution quality replay

---

## Storage Format

### File naming convention
```
data/replay/{instrument_root}/{contract_symbol}/{date}_1m.parquet
data/replay/{instrument_root}/{contract_symbol}/{date}_1s.parquet  (v1.1+)
```

### Required columns (1-minute bars)
| Column | Type | Description |
|---|---|---|
| timestamp | datetime (UTC) | Bar open time |
| open | float | Open price |
| high | float | High price |
| low | float | Low price |
| close | float | Close price |
| volume | int | Bar volume |
| instrument_root | string | MES, MNQ, etc. |
| contract_symbol | string | Concrete contract (e.g., MESH5) |
| session_tag | string | Session window at bar time |

### Annotation columns (joined or separate file)
| Column | Type | Description |
|---|---|---|
| event_type | string | CPI, FOMC, NFP, etc. (null if no event) |
| event_window | string | pre_event, during_event, post_event, none |
| is_holiday | bool | Holiday flag |
| is_half_day | bool | Half-day flag |

---

## Replay Harness Architecture

### Entry point
The replay harness injects data through the **same market-state and execution entry points** used by live services wherever practical.

```
replay_runner.py
  -> loads bar data from Parquet
  -> feeds bars into FeatureExtractor (same as live)
  -> feeds features into MarketStateClassifier (same as live)
  -> feeds state into PlaybookResolver (same as live)
  -> optionally feeds triggers into TriggerEvaluator (same as live)
  -> records decisions to DB or in-memory store
  -> compares against labeled expected outcomes
```

### What replay does NOT do in v1
- Submit real orders (replay is read-only)
- Call broker APIs
- Use AI (replay is deterministic)
- Modify production DB (uses separate test DB or in-memory)

---

## Contract-Native vs Continuous-Series Replay

### Contract-native replay
- Uses actual contract symbols (e.g., MESH5, MESU5)
- Required for: execution tests, reconciliation tests, tick economics validation
- Preserves exact prices as traded

### Continuous-series replay (root symbol)
- Adjusted series for seamless analytics across rollovers
- Required for: market-state classification, multi-month performance reporting
- Adjustment method: back-adjusted by settlement gap at rollover

### v1 decision
- **Contract-native is primary** — all replay runs use actual contract data
- Continuous series is generated on-demand for analytics, not stored as primary source
- Replay harness always knows which concrete contract a bar belongs to

---

## Event Annotations

Event annotations are stored in a separate config or CSV:

```
data/replay/events/economic_calendar.csv
```

| Column | Type | Description |
|---|---|---|
| date | date | Event date |
| time_et | time | Event release time (ET) |
| event_type | string | CPI, FOMC, NFP, etc. |
| tier | int | 1 or 2 |
| description | string | Human-readable |

The replay harness joins event data onto bar data at load time to set `event_window` annotations.

---

## Which Tests Require Which Replay Type

| Test Category | Replay Type | Bar Granularity |
|---|---|---|
| Market state classification | Contract-native or continuous | 1-minute |
| Playbook eligibility | Contract-native | 1-minute |
| Trigger evaluation | Contract-native | 1-minute (1-second in v1.1) |
| Execution quality simulation | Contract-native | 1-second (deferred) |
| Reconciliation | Contract-native | N/A (position snapshots) |
| Multi-month analytics | Continuous | 1-minute |
| Phase readiness scoring | Continuous | Daily aggregates |

---

## v1 Implementation Checklist

- [ ] Define Parquet schema for 1-minute bars
- [ ] Create `data/replay/` directory structure
- [ ] Build `engine/replay/runner.py` harness that feeds bars through FeatureExtractor → Classifier → Resolver
- [ ] Create economic_calendar.csv with at least 3 months of Tier-1/Tier-2 events
- [ ] Write 3 labeled historical sessions for regression testing (1 trend, 1 range, 1 event day)
- [ ] Verify replay produces same classification as live would for identical inputs
