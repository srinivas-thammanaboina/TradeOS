# TradeOS Code Review — Pass 1

## Scope reviewed
This pass focused on the Python engine and repo structure, with emphasis on the highest-risk paths for a trading system:

- startup/bootstrap
- broker adapter and calendar/data wiring
- market-state pipeline
- playbook registry/resolver
- risk and health layers
- storage/bootstrap
- API shell
- current test layout

I did **not** do a deep dashboard/frontend review in this pass. This is mainly a backend / engine review.

---

## Overall verdict
Strong architectural direction, but the current build is still **partially wired** rather than fully production-ready.

The biggest theme is not bad structure. The structure is actually good. The main issue is that several important modules exist but are **not connected end-to-end**, which means the system can boot and look complete while still making decisions from incomplete or placeholder state.

My recommendation is:

1. fix the runtime/boot issues first,
2. wire real market data into market-state,
3. close the configuration and scheduler drift,
4. add focused tests before more feature work.

---

## What is working well

### 1) The repo decomposition is good
The project is broken into sensible bounded areas: broker, market_state, playbooks, risk, health, storage, API, contracts, instruments. That is the right shape for a trading operating system.

### 2) Instrument economics are correctly separated from strategy code
The dedicated instrument registry is the right design. Tick size, tick value, point value, and phase limits belong in a central registry, not scattered across trading logic.

### 3) Risk-budget direction is good
The budget engine is moving in the right direction: tick-based risk, commission/slippage awareness, and “risk may be reduced but not increased.” That is a strong foundation.

### 4) The codebase is readable
The code is generally clear, easy to follow, and the intent of each module is obvious. That matters a lot for a system you will keep evolving.

---

# Findings

## Critical

### CRITICAL-1 — `broadcast_ws` runtime bug in `engine/main.py`
**Files:** `engine/main.py:229-233`

### Problem
`_on_state_change()` and the snapshot callback call `broadcast_ws(app, ...)`, but `broadcast_ws` is **not imported in that scope**.

```python
async def _on_state_change(data: dict) -> None:
    await broadcast_ws(app, data)
market_state_service.on_state_change(_on_state_change)
market_state_service.on_snapshot(lambda data: asyncio.create_task(broadcast_ws(app, {**data, "event": "market_state_snapshot"})))
```

`broadcast_ws` is only imported inside the nested `_broadcast_ws()` helper, not at module scope. That means this will raise `NameError` the first time one of those callbacks fires.

### Why it matters
This breaks market-state broadcasting at runtime and can fail precisely when the engine starts emitting state changes.

### Recommendation
Import `broadcast_ws` once at module level:

```python
from engine.api.app import create_app, broadcast_ws
```

Or consistently use the `_broadcast_ws()` helper instead of calling `broadcast_ws` directly.

### Acceptance criteria
- market-state change callback fires without `NameError`
- snapshot callback fires without `NameError`
- websocket clients receive both state-change and snapshot events

---

### CRITICAL-2 — Live market data is not wired into the market-state pipeline
**Files:**
- `engine/main.py:163-198`
- `engine/market_state/service.py:126-138`
- `engine/market_state/service.py:163-173`

### Problem
The build creates `IBKRMarketDataAdapter` and `MarketStateService`, but I do not see any wiring that:

- subscribes to live quotes/trades
- forwards quote updates into `MarketStateService.update_live_data()`
- starts quote subscriptions for the configured instruments

`MarketStateService.compute_state()` uses `live.last_price` and `live.spread`, but unless something feeds `_live_data`, those values stay empty and the classifier runs on partial defaults.

### Why it matters
This is the most important functional gap in the current engine. The market-state system can appear alive while classifying off `0` / `None`-based state.

### Recommendation
At startup, after broker/data adapter initialization:

1. subscribe quotes for all active instruments
2. attach a callback that normalizes quote payloads
3. call `market_state_service.update_live_data(root, normalized_quote)` on every tick
4. confirm the cadence loop is operating on fresh live data, not empty defaults

### Acceptance criteria
- market-state snapshots show non-null live price and spread-derived behavior during RTH
- classifier output changes in response to live quote changes
- adapter reconnect restores subscriptions automatically

---

### CRITICAL-3 — Feature extractor and classifier are mismatched
**Files:**
- `engine/market_state/features.py:21-76`
- `engine/market_state/classifier.py:24-84`
- `engine/market_state/contracts.py`

### Problem
`MarketStateClassifier` depends on fields like:

- `intraday_trend_slope`
- `realized_vol_bucket`
- `latency_quality_flag`

But `FeatureExtractor.extract()` does not calculate those fields. It currently computes only a small subset:

- gap
- overnight range
- level distances
- spread quality
- event flags

That means several classifier branches are effectively unreachable or mostly default-driven.

### Why it matters
This creates a false sense of completeness. The regime engine looks richer than it actually is.

### Recommendation
Either:

- implement the missing feature calculations now, or
- simplify the classifier so it only uses features that are actually produced.

Do not keep “phantom branches” in a live classification engine.

### Acceptance criteria
- every classifier branch is backed by real extracted features
- test cases exist for each major regime output
- feature coverage matrix exists: `feature -> producer -> consumer`

---

## High

### HIGH-1 — Scheduler ignores configured times and hardcodes the session
**Files:** `engine/scheduler.py:45-108`, `engine/config.py`

### Problem
The scheduler hardcodes times like 07:50, 08:00, 09:30, 16:00, 18:00 instead of deriving them from config and session rules.

That means values such as:
- `RTH_START`
- `RTH_END`
- `PLAN_APPROVAL_DEADLINE`
- `EOD_REVIEW_TIME`
- `WEEKLY_REVIEW_TIME`

are not the actual source of truth for scheduling.

### Why it matters
This will drift. The docs/spec say session windows are configurable, but the scheduler still behaves like a fixed script.

### Recommendation
Build cron triggers from config/session policy instead of hardcoding them.

At minimum:
- derive approval deadline from `PLAN_APPROVAL_DEADLINE`
- derive close and EOD review from `RTH_END` / `EOD_REVIEW_TIME`
- centralize schedule construction in one helper

### Acceptance criteria
- changing config changes scheduler behavior without code edits
- one source of truth exists for session timing
- tests validate schedule generation from config

---

### HIGH-2 — Multi-instrument support is incomplete despite multi-instrument config
**Files:**
- `engine/main.py:99-101`
- `engine/scheduler.py:223-227`
- `engine/market_state/service.py:234-239`
- `engine/scheduler.py:177-190`
- `engine/scheduler.py:245-249`

### Problem
The system advertises multiple default instruments (`MES,MNQ`), but the market-state service only starts a cadence loop for `instruments[0]`. Morning data is pulled for all instruments, but state computation and pre-close checks use only the first one.

### Why it matters
This creates hidden inconsistency. A user can believe TradeOS is watching both MES and MNQ when only the first instrument is actively classified.

### Recommendation
Choose one of two directions explicitly:

**Option A:** v1 is truly single-instrument → enforce that in config and UI.

**Option B:** v1 is multi-instrument → store per-instrument state and run independent loops / snapshots / decisions.

### Acceptance criteria
- either config rejects multiple instruments in v1, or
- each configured instrument gets its own live feed, state, snapshot, and resolver path

---

### HIGH-3 — Broker connection config is overloaded and confusing
**Files:** `engine/main.py:145-152`, `engine/config.py`

### Problem
`BROKER_API_KEY` is used as IBKR host and `BROKER_SECRET_KEY` is used as IBKR port:

```python
host=settings.BROKER_API_KEY
port=int(settings.BROKER_SECRET_KEY)
```

At the same time, `BROKER_BASE_URL` and `BROKER_DATA_URL` also exist in config.

### Why it matters
This is a maintenance and operational footgun. The names imply one thing, the code uses them for another. That creates deployment mistakes and makes secrets/config much harder to reason about.

### Recommendation
Use explicit IBKR socket settings:

- `IBKR_HOST`
- `IBKR_PORT`
- `IBKR_CLIENT_ID`
- `IBKR_PAPER_MODE`

Keep generic adapter config only if you actually support multiple broker families with consistent semantics.

### Acceptance criteria
- env var names match runtime behavior
- no broker host/port values are stored in misleading “API key/secret” fields
- `.env.example` is consistent with the engine bootstrap

---

### HIGH-4 — Playbook resolver is created without `db_pool` or `session_calendar`
**Files:**
- `engine/main.py:178`
- `engine/playbooks/resolver.py:36-39`
- `engine/playbooks/resolver.py:138-163`

### Problem
`PlaybookResolver` supports DB-backed persistence via `resolve_and_store()` and optional calendar integration, but `main.py` creates it like this:

```python
playbook_resolver = PlaybookResolver(playbook_registry)
```

That means:
- `db_pool` is `None`
- `session_calendar` is `None`

So the resolver cannot persist eligibility events and is only partially wired.

### Why it matters
This weakens one of the system’s best ideas: explainable playbook eligibility with an audit trail.

### Recommendation
Instantiate it with the actual dependencies:

```python
playbook_resolver = PlaybookResolver(
    playbook_registry,
    session_calendar=session_calendar,
    db_pool=db_pool,
)
```

### Acceptance criteria
- eligibility events are persisted in DB
- resolver output is traceable by session and snapshot ID
- session-window logic is driven by real calendar context

---

## Medium

### MEDIUM-1 — RiskManager accounting is easy to desynchronize
**Files:** `engine/risk/risk_manager.py:115-133`

### Problem
Open-position tracking is split across two separate calls:

- `mark_setup_filled()` increments open position count and trade count
- `track_position_opened()` increments per-instrument count

If a caller forgets to invoke both in the right order, global and per-instrument state diverge.

### Why it matters
Risk state drift is dangerous in a live trading engine. You do not want entry guards depending on implicit caller discipline.

### Recommendation
Collapse this into one single authoritative method, for example:

```python
record_position_opened(setup_id, instrument_root)
```

And one matching close method.

### Acceptance criteria
- one open-position path
- one close-position path
- tests prove counters stay in sync

---

### MEDIUM-2 — Calendar/event support is still a stub in critical places
**Files:** `engine/broker/ibkr_calendar.py:161-186`

### Problem
Important futures-specific calendar functions are still placeholders:

- `is_market_open_today()` only blocks Saturdays and does not check actual holidays
- `get_economic_events()` always returns `[]`

### Why it matters
This directly affects no-trade policies, event blackouts, and holiday/session handling.

### Recommendation
Before live use, back this with a real calendar source and explicit holiday coverage.

At minimum:
- CME holiday handling
- Sunday reopen behavior
- half-day handling
- Tier-1 event source for CPI / FOMC / NFP

### Acceptance criteria
- holiday test cases pass
- event blackout behavior can be tested from real event fixtures
- market-open checks no longer depend on a Saturday-only rule

---

### MEDIUM-3 — Bot health exists, but is not yet governing the live system
**Files:**
- `engine/health/governor.py`
- `engine/playbooks/resolver.py:46, 103-105, 165-179`
- `engine/main.py:200-203, 247`

### Problem
The health governor exists and has a sensible scoring model, but I do not see it actually driving:

- playbook suppression with real health tiers
- risk-budget reduction
- execution blocking / flatten policy

The resolver still defaults to `bot_health_ok=True`.

### Why it matters
This leaves a gap between architecture and actual protection. The system has a governor object, but the engine still behaves mostly as if it is healthy by default.

### Recommendation
Wire health into:
- playbook resolution
- budget engine
- execution permission checks
- pre-close / startup safety checks

### Acceptance criteria
- degraded/critical/emergency tiers change runtime behavior
- one integration test covers a penalty escalation path end-to-end

---

### MEDIUM-4 — API docstring overstates what is implemented
**Files:** `engine/api/app.py:1-4`

### Problem
The module docstring says:

- JWT middleware
- Redis subscriber
- all routes require JWT except `/auth/login`

But in the reviewed file I only see:
- app creation
- health endpoint
- websocket endpoint
- helper functions for JWT and broadcast

The docstring is ahead of the implementation.

### Why it matters
This is a documentation drift issue more than a code issue, but it makes review and debugging harder because it claims stronger guarantees than the file actually enforces.

### Recommendation
Tighten the docstring to reflect current behavior, or implement the missing pieces.

---

## Testing gaps

### TEST-1 — Test directories are effectively empty in the reviewed tree
**Observed state:**
- `tests/unit` contains only `__init__.py`
- `tests/smoke` contains only `__init__.py`

### Why it matters
For a trading engine, the minimum valuable test set should cover:

- risk entry blocking
- market-state classification
- playbook eligibility
- broker adapter normalization
- scheduler schedule generation
- rollover policy
- health-score thresholds

### Recommendation
Add a small but meaningful test pack before expanding features:

1. `test_risk_manager.py`
2. `test_budget_engine.py`
3. `test_market_state_classifier.py`
4. `test_playbook_resolver.py`
5. `test_scheduler_from_config.py`
6. `test_ibkr_status_normalization.py`

---

## Priority order I recommend

### Fix immediately
1. `broadcast_ws` NameError in `engine/main.py`
2. wire market-data subscriptions into `MarketStateService.update_live_data()`
3. resolve feature/classifier mismatch

### Fix before paper trading confidence tests
4. stop hardcoding scheduler times
5. decide single-instrument vs real multi-instrument behavior
6. clean up broker env/config naming
7. instantiate `PlaybookResolver` with real dependencies

### Fix before live trading
8. finish calendar + event sourcing
9. fully wire health governor into decisions
10. add real unit tests around risk / state / resolver / broker normalization

---

## Bottom line
This repo is **worth continuing**. I would not rewrite it.

But I would also **not trust it yet as a complete futures engine** because too many important protections and data flows are still only partially connected.

The good news is that the problems are fixable without changing the repo’s architecture. The architecture is the strongest part. The next step is to make the runtime behavior match the design.
