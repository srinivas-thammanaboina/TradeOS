# Agent 1 Code Review — TradeOS (Pass 2)

## Scope of this review

This pass focused primarily on the **engine/backend/infrastructure path** because that is the highest-risk area for a futures trading system:

- startup / configuration / compose
- broker adapter and market data wiring
- market-state pipeline
- playbook / risk / health core logic
- API health / auth surface
- test coverage and implementation completeness

I did **not** do a deep UI/React review in this pass.

---

## Overall verdict

The project structure is strong and much better aligned to the intended architecture than the earlier SELF.CLONE versions. The separation into broker, market state, playbooks, risk, health, quality, analytics, experiments, API, and storage modules is clean and easy to reason about.

That said, the current repo still looks like a **good architectural skeleton with several critical implementation gaps/bugs**, not a fully production-ready futures engine yet.

The biggest issues are not style problems. They are mostly:

1. **environment / compose mismatches that can break startup**
2. **false-positive health reporting**
3. **market-state decisions being computed from invalid or incomplete data**
4. **event-day / overnight logic being too coarse or incorrect**
5. **phase / risk logic not fully honoring dynamic runtime state**
6. **market-data adapter callback/subscription bugs**
7. **almost no actual test coverage**

---

## What is working well

### 1. Architecture is much clearer

The repo now has a much better modular shape than a typical “all-in-one trading bot” codebase. The split between:

- `engine/broker`
- `engine/market_state`
- `engine/playbooks`
- `engine/risk`
- `engine/health`
- `engine/quality`
- `engine/api`
- `engine/storage`

is a strong base.

### 2. Startup flow is easy to follow

`engine/main.py` is readable and the boot order is sensible:
config → DB → Redis → rules → instruments → contracts → playbooks → broker → market state → scheduler → API.

### 3. Risk and health thinking is moving in the right direction

The intent is good:

- deterministic live path
- no AI in hot path
- explicit risk manager
- separate health governor
- separate budget engine
- separate playbook registry/resolver

That is the right operating-system style direction.

### 4. The project is already documenting its constraints clearly

README, docs, environment variables, and modular naming all suggest a disciplined system rather than a random strategy script. That is a good sign.

---

## Critical findings

## 1. Docker quick start is broken as written

### Files
- `.env.example`
- `docker-compose.yml`
- `engine/config.py`

### Problem

The provided quick-start path implies:

```bash
cp .env.example .env
docker compose up -d
```

But `.env.example` sets:

- `POSTGRES_HOST=localhost`
- `REDIS_HOST=localhost`

Inside the **engine container**, `localhost` refers to the engine container itself, not the Postgres/Redis containers.

In Compose, the correct hostnames should usually be the service names:

- `db`
- `redis`

### Impact

A developer following the documented path can get a broken stack immediately, even though Compose starts.

### Recommendation

Use one of these approaches:

1. Make `.env.example` container-friendly by default:
   - `POSTGRES_HOST=db`
   - `REDIS_HOST=redis`
2. Or split environment examples:
   - `.env.local`
   - `.env.docker`
3. Or override these vars in `docker-compose.yml` explicitly for the engine service.

### Priority
**High**

---

## 2. Redis health can report as healthy even when Redis failed

### File
- `engine/main.py`
- `engine/api/app.py`

### Problem

Startup falls back to `_NullRedis` when Redis connection fails.

In `engine/main.py`, `_NullRedis.ping()` always returns `True`.

Then `create_app(..., redis_client)` stores that stub on app state. The `/health` endpoint later calls `redis_client.ping()` and will mark Redis healthy.

### Why this is dangerous

This creates a **false-positive health report**. Operationally, this is worse than simply reporting degraded. You can think Redis is alive when it is not.

### Recommendation

Replace the current stub behavior with one of these:

- store a real flag like `app.state.redis_is_stub = True`
- or make `_NullRedis.ping()` return `False`
- or keep the stub for runtime safety, but report dependency state separately

Suggested model:

- `redis_runtime_client` can be a stub
- `redis_dependency_status` must reflect real connectivity

### Priority
**High**

---

## 3. Market state can be computed using `0` as the current price

### Files
- `engine/scheduler.py`
- `engine/market_state/service.py`

### Problem

In the morning flow, scheduler calls `market_state_svc.compute_state(primary)` immediately after morning context load.

But in `MarketStateService.compute_state()`, the feature extraction uses:

```python
current_price=live.last_price or 0
```

So if live data has not arrived yet, the system computes market state from **price = 0**.

### Why this is dangerous

That can corrupt:

- gap calculations
- distance from prior levels
- overnight-relative features
- regime classification
- stored snapshots
- downstream playbook eligibility

### Recommendation

Do not compute state unless one of these is true:

- live last price is available
- or a valid fallback reference price exists (for example, pre-open reference from a proper historical pull)

Suggested guard:

```python
if live.last_price is None:
    raise / skip / defer snapshot with reason="no_live_price"
```

Also update the scheduler so the first snapshot only happens after valid live market data or a proper pre-open reference is present.

### Priority
**High**

---

## 4. Latency quality logic exists, but is never actually used

### Files
- `engine/market_state/features.py`
- `engine/market_state/classifier.py`
- `engine/market_state/service.py`

### Problem

`FeatureExtractor.extract()` supports `quote_age_ms` and sets `latency_quality_flag`.

The classifier then has a hard branch for:

- `features.latency_quality_flag == "critical"`

But `MarketStateService.compute_state()` never passes `quote_age_ms` into the extractor.

So the latency path is effectively dead and defaults to normal.

### Impact

One of the explicit risk protections in the classifier is not actually active.

### Recommendation

Track quote age from market-data timestamps and pass it into feature extraction. If you do not have reliable quote age yet, explicitly mark that protection as unimplemented instead of silently defaulting to normal.

### Priority
**High**

---

## 5. Event-day handling is too coarse and effectively marks the whole day as active

### Files
- `engine/market_state/morning_data.py`
- `engine/market_state/service.py`
- `engine/market_state/classifier.py`

### Problem

`MorningDataPull` marks `ctx.is_event_day = True` if a Tier-1 event exists on that date.

Then `MarketStateService.compute_state()` builds:

```python
event_calendar.append({"type": morning.event_type, "active": True})
```

That means the classifier sees the event as active whenever the session is computed, not only during the actual blackout/cooldown window.

### Impact

The bot can treat the **entire session** as if the event window is active, which is much more restrictive than the intended event-blackout logic.

### Recommendation

Separate these states clearly:

- `is_event_day`
- `is_in_pre_event_blackout`
- `is_in_release_window`
- `is_in_post_event_cooldown`
- `event_reentry_allowed`

The classifier should use the **actual active blackout status**, not the existence of an event somewhere on the calendar.

### Priority
**High**

---

## 6. Overnight / morning context computation is not reliable yet

### Files
- `engine/market_state/morning_data.py`
- `engine/broker/ibkr_data.py`

### Problems

There are several issues here:

#### 6a. No concrete contract resolution

`MorningDataPull` still has:

```python
# TODO: Use rollover service to resolve concrete contract
concrete_symbol = None
```

So it falls back to the root symbol rather than the actual active contract.

#### 6b. Historical bars use `useRTH=True`

`IBKRMarketDataAdapter.get_historical_bars()` requests historical bars with:

```python
useRTH=True
```

That is a major problem for **overnight / Globex** calculations.

#### 6c. Gap is approximated incorrectly

Morning gap is computed as:

```python
last_overnight = ctx.overnight_high  # Approximate
```

Using overnight high as “last overnight price” is not a valid gap model.

### Impact

This can make all of these wrong:

- prior session references
- overnight high/low
- overnight inventory direction
- gap ticks
- pre-open market state

### Recommendation

Fix this before relying on market-state or playbook gating:

1. resolve the concrete front-month contract from rollover service
2. use a futures-appropriate historical request for overnight data
3. calculate gap from a real reference price, not overnight high
4. explicitly distinguish:
   - prior RTH close/settle
   - overnight session range
   - pre-open last trade/reference

### Priority
**High**

---

## 7. Dynamic phase logic is not fully propagated into execution risk

### Files
- `engine/scheduler.py`
- `engine/risk/risk_manager.py`
- `engine/risk/budget_engine.py`

### Problem

Scheduler resolves runtime phase from DB state and overrides.

But `RiskManager.check_entry_allowed()` still uses:

```python
self.settings.BOT_PHASE
```

and `BudgetEngine` falls back to:

```python
phase or self.settings.BOT_PHASE
```

That means the system can **display or derive** a later phase while the core risk sizing still behaves like the original startup phase unless every caller manually injects the current phase.

### Impact

You can get mismatched behavior between:

- scheduler/session phase
- health/status phase
- actual risk/size enforcement

### Recommendation

Phase must come from a single authoritative runtime source.

Good options:

- a `PhaseService`
- or `app.state.current_phase`
- or a session-scoped runtime context injected into risk/budget decisions

Do not let core risk enforcement depend on static env phase after startup.

### Priority
**High**

---

## 8. Several date calculations are timezone-naive

### Files
- `engine/scheduler.py`
- `engine/api/app.py`
- `engine/broker/ibkr_calendar.py`

### Problem

The code uses `date.today()` in multiple places while the bot is clearly meant to run in ET/session-aware logic.

Examples include:

- daily session creation
- health endpoint plan lookup
- market-open check
- EOD review references

### Why this matters

If the container/server timezone is not ET, the bot can attach actions to the wrong session date.

This is especially risky around:

- Sunday evening futures open
- UTC-hosted infrastructure
- pre-midnight / post-midnight boundaries

### Recommendation

Replace `date.today()` with timezone-aware equivalents, for example:

```python
datetime.now(self.tz).date()
```

or use a single helper function for “trading date in bot timezone”.

### Priority
**High**

---

## 9. `IBKRMarketDataAdapter` trade subscription flow is broken

### File
- `engine/broker/ibkr_data.py`

### Problems

#### 9a. `_trade_callback` is never actually fired

The class stores `_trade_callback`, but `_handle_tickers()` only invokes `_quote_callback`.

So `subscribe_trades()` does not provide a real trade callback path.

#### 9b. `subscribe_trades()` can overwrite quote-callback behavior

When trade subscriptions use `subscribe_quotes([symbol], callback)`, the callback passed into quote subscription becomes the trade callback, which can clobber existing quote callback behavior.

#### 9c. Duplicate event-handler registration risk

`subscribe_quotes()` adds:

```python
self.ib.pendingTickersEvent += self._handle_tickers
```

on each call, but there is no guard to ensure the handler is only attached once.

### Impact

This can lead to:

- missed trade callbacks
- wrong callback routing
- duplicate event processing
- hard-to-debug repeated state updates

### Recommendation

Refactor callback management:

- attach the IB event handler exactly once
- keep quote and trade subscribers separate
- explicitly fan out quote/trade events to both subscriber groups
- remove handlers during disconnect if needed

### Priority
**High**

---

## 10. Test coverage is effectively missing

### Repo areas
- `tests/unit`
- `tests/integration`
- `tests/smoke`

### Problem

The test directories currently appear to contain only `__init__.py` placeholders and no real test suites.

### Impact

For a futures trading engine, this is a major risk. The most failure-prone areas are exactly the ones that need tests:

- session date logic
- market-state classification transitions
- event blackout windows
- risk caps / duplicate prevention
- size calculation from tick economics
- broker status normalization
- stale-ack transitions
- phase promotion / overrides

### Recommendation

Before calling the build “completed,” add at least:

#### Unit tests
- `FeatureExtractor`
- `MarketStateClassifier`
- `PlaybookResolver`
- `RiskManager`
- `RiskBudgetEngine`
- `SessionCalendarService`
- IB status normalization helpers

#### Integration tests
- startup with test DB + Redis
- migration runner
- daily session creation
- first market-state snapshot flow
- health endpoint dependency states

#### Smoke tests
- API boot
- `/health`
- auth login flow
- websocket connect/disconnect

### Priority
**High**

---

## Important medium-priority findings

## 11. Broker abstraction is declared, but startup is still hard-wired to IBKR

### File
- `engine/main.py`

### Problem

The config exposes `BROKER_ADAPTER`, but startup still directly instantiates `IBKRBrokerAdapter`.

### Why it matters

This is not fatal for v1 if IBKR is the only intended broker. But it is inconsistent with the architecture and can mislead future development.

### Recommendation

Either:

- make the adapter selection explicit and config-driven
- or remove the abstraction illusion for now and clearly mark IBKR as the only supported runtime broker

### Priority
**Medium**

---

## 12. Async broker callbacks are not handled consistently

### File
- `engine/broker/ibkr_adapter.py`

### Problem

Broker callbacks such as `_on_fill`, `_on_order_status`, `_on_error`, `_on_disconnect` are invoked as plain callables. If an async callback is ever passed in, it will not be awaited.

### Recommendation

Use the same safe callback helper pattern already present in `MarketStateService`.

### Priority
**Medium**

---

## 13. WebSocket endpoint has no authentication

### File
- `engine/api/app.py`

### Problem

`/ws` currently accepts connections without auth.

### Why it matters

For a local-only dev setup this may be acceptable, but for a trading dashboard this should not be left open by default.

### Recommendation

Require either:

- cookie-based session auth
- or JWT bearer / query token during WebSocket connect

### Priority
**Medium**

---

## 14. Scheduler still contains critical execution-path TODOs

### File
- `engine/scheduler.py`

### Problem

Important operational pieces are still placeholders:

- plan generation for Apprentice+
- start execution engine
- flatten all positions on close

### Why it matters

Those are not cosmetic TODOs. They are core trading-engine behaviors.

### Recommendation

Until these are implemented, avoid framing the build as fully complete.

### Priority
**Medium**

---

## 15. `RiskBudgetEngine.reset_for_session()` accepts `account_equity` but ignores it

### File
- `engine/risk/budget_engine.py`

### Problem

The parameter exists but is unused. This is a small issue, but it suggests the session budget model is not fully wired yet.

### Recommendation

Either use the parameter or remove it until needed.

### Priority
**Medium**

---

## 16. Some method signatures suggest partial implementation or drift

### File
- `engine/risk/risk_manager.py`

### Problem

`check_entry_allowed()` accepts parameters like `session_id` and `current_time`, but does not use them.

This is not harmful by itself, but it suggests unfinished planned logic or signature drift.

### Recommendation

Either:

- implement the intended checks
- or remove the unused parameters for clarity

### Priority
**Medium**

---

## Suggested priority order to fix

## Fix now before deeper live testing

1. Compose/env host mismatch
2. False Redis health reporting
3. Zero-price market-state snapshots
4. Latency quality not wired
5. Event-day handling too coarse
6. Overnight/morning data correctness
7. Dynamic phase not propagated into risk/sizing
8. Timezone-naive date handling
9. Market-data callback/subscription bugs
10. Add real automated tests

## Fix next

11. Broker adapter selection consistency
12. Async broker callback handling
13. WebSocket auth
14. Scheduler TODO completion
15. Small API/signature cleanup

---

## Recommended immediate patch plan

### Patch Set A — correctness / safety

- fix `.env.example` for Docker
- change Redis health reporting to reflect real connectivity
- block market-state compute when no valid live/reference price exists
- pass `quote_age_ms` into feature extraction
- use timezone-aware trading-date helper everywhere

### Patch Set B — futures domain correctness

- resolve concrete contracts in morning pull
- separate RTH and overnight historical requests correctly
- compute real gap reference
- implement actual event blackout/cooldown activation instead of whole-day activation

### Patch Set C — runtime reliability

- centralize phase resolution for risk/budget logic
- fix `IBKRMarketDataAdapter` callback model
- add unit tests around classifier/risk/calendar/budget
- add integration tests around startup, sessions, and `/health`

---

## Bottom line

This is a **promising and well-structured codebase**, but I would **not** treat it as production-ready or even “implementation complete” yet.

The main reason is not architecture. The architecture is good.

The main reason is that several important control paths still contain either:

- correctness bugs
- placeholder logic
- misleading health behavior
- or missing tests in exactly the places that matter most for a futures engine.

If you fix the high-priority items above, the project will move from **good scaffold** to **serious engine candidate**.
