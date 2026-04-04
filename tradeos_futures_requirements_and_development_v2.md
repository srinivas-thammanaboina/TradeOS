# TradeOS Futures Requirements & Development Blueprint v2

> Futures-first evolution plan for the current SELF.CLONE / TradeOS architecture.
>
> This document rewrites the earlier TradeOS development plan into a **futures trading friendly** setup while preserving the strong foundations already present in the current repo/docs: Python engine, FastAPI API, React dashboard, Postgres, Redis, Docker/nginx deployment, scheduler-driven orchestration, immutable audit logs, and a strict no-AI live execution hot path.
>
> Primary goal: build a disciplined, scalable **futures trading operating system** that can grow from supervised execution into governed autonomy.

---

# 1. Product intent

TradeOS Futures is **not** an indicator bot and **not** a signal scrapbook. It is a market operating system with five permanent jobs:

1. classify market state,
2. enable or suppress playbooks,
3. allocate bounded risk,
4. execute futures orders with exchange-aware controls,
5. learn only through governed experiments.

The current system already has a strong discipline shell. This blueprint keeps that shell and replaces the options-first assumptions with a futures-native domain model.

---

# 2. Futures-first product requirements

## 2.1 Primary trading scope

Version 1 should start narrow.

### Supported instruments for v1
- MES (Micro E-mini S&P 500)
- MNQ (Micro E-mini Nasdaq-100)

### Supported instruments for v1.1 or v2
- ES (E-mini S&P 500)
- NQ (E-mini Nasdaq-100)
- M2K / RTY only after the system proves stable on ES-family behavior

### Deliberately excluded in v1
- options
- spreads
- multi-leg strategies
- cross-broker smart routing
- overnight swing holds
- discretionary manual trade drafting during live session

## 2.2 Core product promises

The system must:
- understand futures contract metadata,
- understand Globex and RTH session boundaries,
- handle tick size and point value correctly,
- maintain strict daily and session risk limits,
- enforce flat-by-policy modes where configured,
- support bracket/OCO order management,
- support partials,
- detect data, broker, and health anomalies,
- journal every decision path,
- distinguish between a correct trade and a correct no-trade.


## 2.3 Broker and connectivity policy for v1

Version 1 must explicitly commit to **IBKR as the first futures broker**.

Why:
- the existing SELF.CLONE operational base already assumes IB Gateway / Docker / droplet-style deployment,
- broker order lifecycle semantics affect idempotency, reconciliation, bracket behavior, and restart recovery,
- keeping v1 broker choice explicit reduces rework during execution-engine implementation.

### v1 policy
- Primary live/paper broker: **Interactive Brokers**
- Primary connectivity path: **IB Gateway / socket API**
- Deployment assumption: same containerized or droplet-hosted operational model already used in the current project
- Architecture rule: all execution still flows through a `BrokerAdapter` so later evaluation of other futures-native venues remains possible

### Future evaluation policy
Later phases may evaluate additional futures-native connectivity, but broker abstraction does **not** mean v1 should remain unnamed. V1 is IBKR-first and adapter-based.

## 2.4 Non-goals

The system is not trying to:
- discover edge from chat prompts during market hours,
- become fully self-directing on day one,
- optimize for maximum trade count,
- trade every session,
- imitate a discretionary trader line-by-line.

---

# 3. Futures-specific operating principles

## 3.1 Instrument discipline
- Start with micros only in live trading.
- Promote to minis only after competence gates are met.
- Every symbol must map to a normalized instrument spec.
- All risk calculations must use tick size, tick value, and point value from instrument metadata, not hardcoded assumptions in strategy code.

## 3.2 Session discipline
- Distinguish Globex overnight from RTH.
- Distinguish pre-open, open, opening drive, lunch, afternoon, and settlement windows.
- Session state must influence whether playbooks are enabled.
- Event windows must be able to force reduced mode or no-trade mode.

### Default session taxonomy for index futures (ET)

These windows must live in `session_calendar_service` config rather than being implied in strategy code.

| Window | Time (ET) | Notes |
|---|---|---|
| Globex overnight | 6:00 PM – 9:00 AM | observation + limited overnight-specific logic only |
| Pre-open | 9:00 AM – 9:30 AM | observation only; build opening context |
| Opening drive | 9:30 AM – 10:15 AM | only opening-drive-eligible playbooks |
| Mid-morning | 10:15 AM – 11:30 AM | full or reduced mode based on state |
| Lunch | 11:30 AM – 1:00 PM | reduced mode by default |
| Afternoon | 1:00 PM – 3:30 PM | state-dependent re-enablement |
| Settlement / close window | 3:30 PM – 4:00 PM | flatten policy and late-entry restrictions |
| Post-close / maintenance transition | 4:00 PM – 6:00 PM | no new entries |

Special days such as holidays, half-days, and exchange maintenance exceptions must override these defaults through calendar configuration.

## 3.3 Risk discipline
- Hard risk rules remain above all model, playbook, and operator preference logic.
- Daily loss and session loss limits must stop new entries immediately when breached.
- Risk must be defined in ticks, points, and dollars simultaneously.
- Trade quality must be evaluated net of slippage and commissions.

## 3.4 Learning discipline
- No direct autonomous rule mutation in the live path.
- All changes to playbooks, thresholds, and risk budgets flow through experiment governance.
- A no-trade decision can be a successful outcome.

## 3.5 AI discipline
- No AI in the live execution hot path.
- AI may be used only for post-session review, summarization, debate item drafting, report generation, or assisted documentation.
- Market-state classification, playbook eligibility, sizing, and order management must remain deterministic in v1.

---

# 4. Futures-specific architecture target

## 4.1 High-level flow

```text
Market data ingest
  -> Session calendar & contract metadata
  -> Market State Engine
  -> Playbook Resolver
  -> Risk Budget Engine
  -> Trigger Evaluation
  -> Expression / instrument selector
  -> Order & position manager
  -> Execution Quality Governor
  -> Bot Health Governor
  -> Journaling / Retrospection / Experiments
  -> Dashboard / Operator Controls
```

## 4.2 Futures-native domain objects

Every trade decision must reference:
- session model used,
- active contract,
- rollover state,
- instrument tick size,
- tick value / point value,
- playbook,
- market-state snapshot,
- risk budget allocation,
- execution quality snapshot,
- bot health snapshot.

## 4.3 Service boundaries

### Core services
- `market_data_service`
- `contract_metadata_service`
- `session_calendar_service`
- `market_state_service`
- `playbook_service`
- `risk_engine`
- `execution_engine`
- `position_manager`
- `execution_quality_service`
- `bot_health_service`
- `retrospection_service`
- `experiment_service`
- `dashboard_api`

### Keep from existing system
- FastAPI API layer
- Redis event bus / pub-sub
- Postgres source of truth
- Dockerized services
- immutable operator audit log
- phase model: Student -> Apprentice -> Autonomous

---

# 5. Futures domain requirements

## 5.1 Instrument specification registry

Create a canonical instrument registry for each supported futures symbol.

Each record must include:
- symbol root
- display name
- exchange
- product group
- contract size
- point value
- tick size
- tick value
- currency
- RTH session times
- Globex session times
- maintenance break window
- expiry cycle
- rollover convention
- price format precision
- minimum order size
- maximum allowed size by phase

Example fields for MES:
- root: `MES`
- exchange: `CME`
- tick_size: `0.25`
- point_value: `5.00`
- tick_value: `1.25`

Example fields for ES:
- root: `ES`
- exchange: `CME`
- tick_size: `0.25`
- point_value: `50.00`
- tick_value: `12.50`

## 5.2 Contract lifecycle requirements

The engine must:
- identify active front-month contract,
- know the next contract,
- support manual or automatic rollover cutoff,
- prevent opening new positions in stale or expired contracts,
- preserve historical analytics by root symbol and by concrete contract,
- normalize performance reporting across rollovers.

### Rollover policy

Rollover must not rely on expiry date alone.

Use a **hybrid rollover policy**:
- configurable earliest switch date for each quarterly cycle,
- preferred automatic switch when next-contract liquidity overtakes current front month,
- manual override capability with audit trail,
- hard stop on opening new positions once stale-contract cutoff is reached,
- explicit distinction between `active_for_new_entries` and `still_allowed_for_position_management`.

### Data continuity policy

The system must preserve both:
- **concrete contract data** for execution correctness, tick economics, fills, and reconciliation,
- **continuous / analytics series** for selected market-state features and higher-level performance reporting.

Replay and analytics must be able to distinguish between:
- unadjusted contract-native prices,
- continuous or adjusted analytics series.

## 5.3 Order model requirements

Support these order intents in v1:
- market
- limit
- stop market
- stop limit
- bracket order
- OCO child exits
- scale-out partial exits
- flatten-all emergency action

Support these order states:
- pending_submit
- acknowledged
- partially_filled
- filled
- canceled
- rejected
- stale_ack
- unknown_needs_reconcile

### `stale_ack` definition
`stale_ack` means the local engine has submitted an order intent but has not received a reliable broker acknowledgment within the configured timeout window.

Required behavior:
- mark the order as `stale_ack`,
- freeze duplicate resubmission for the same intent until reconciliation runs,
- immediately query broker open orders / recent status updates,
- if broker state confirms the order exists, rebind local state instead of resubmitting,
- if broker state remains unknown past a second threshold, escalate to `unknown_needs_reconcile` and block fresh entries for that instrument or strategy lane until resolved.

The timeout thresholds must be config-driven and broker-specific.

## 5.4 Position model requirements

Each position record must include:
- instrument root
- concrete contract symbol
- side
- quantity
- remaining quantity
- avg entry price
- avg exit price
- realized pnl
- unrealized pnl
- commission_estimate
- commission_actual
- initial stop distance in ticks
- initial target distance in ticks
- bracket linkage ids
- entry reason
- exit reason
- session tag
- playbook id
- experiment id if applicable

---

# 6. Futures-specific data requirements

## 6.1 Market data

The system needs at minimum:
- real-time top of book or last trade feed,
- bid/ask spread or reasonable quote proxy,
- intraday bars,
- historical intraday data for replay,
- exchange calendar / session schedule,
- economic event calendar.

Calendar support must include:
- regular sessions,
- half-days,
- holiday closures,
- maintenance windows,
- session exceptions that can alter playbook eligibility or flatten policy.

## 6.2 Minimum bar support
- 1-second or tick-derived event stream if available for execution quality
- 1-minute bars for market-state and playbook analytics
- optional 5-minute bars for dashboard summaries

## 6.3 Execution quality features
- quote age
- spread
- fill latency
- slippage vs decision reference
- slippage vs midpoint if available
- adverse excursion after fill
- reject rate
- cancel/replace frequency

## 6.4 Historical replay requirements
- replay by contract
- replay by root symbol
- replay with event windows marked
- replay with session segmentation marked
- replay preserving tick economics

### Replay data strategy for v1
The project must define replay infrastructure before market-state and playbook development accelerates.

Minimum v1 replay policy:
- store replayable intraday bars in a normalized internal format,
- support contract-native replay for execution and reconciliation tests,
- support root-symbol or continuous-series replay for selected analytics,
- persist session tags and event-window annotations with replay datasets,
- make the replay harness inject data through the same market-state and execution entry points used by live services whenever practical.

A minimal decision record must specify:
- source of replay data,
- bar granularity available,
- whether tick data exists or is deferred,
- historical retention constraints,
- how event annotations are joined onto replay runs.

---

# 7. Futures playbook model

TradeOS Futures should use **playbooks**, not one-off setups. A playbook is a reusable behavior template that becomes eligible only when the market state and session context allow it.

## 7.1 Required playbook fields
- playbook code
- name
- description
- allowed instruments
- allowed market states
- invalid market states
- valid session windows
- invalid event windows
- required confirmations
- invalidation logic
- default stop model
- default target model
- default partial logic
- expected hold time
- expected MAE / MFE ranges
- max daily attempts
- minimum sample count before promotion

## 7.2 Seed playbooks for futures v1

These are the initial examples that should be encoded into the registry:

1. **trend_continuation_pullback**
   - Use on trending sessions after initial directional acceptance.
   - Valid on MES / MNQ first.
   - Entry after pullback into defined support/resistance or moving reference with confirmed continuation.

2. **opening_drive_continuation**
   - Use when opening drive is clean and participation remains directional.
   - Must be suppressed on choppy or failed open behavior.

3. **failed_breakout_reversal**
   - Use when an attempted expansion above/below a key area fails and price re-enters prior value.
   - Must require clear invalidation and reduced size until sample count proves edge.

4. **range_rejection_scalp**
   - Use only in range state.
   - Must be disabled when trend expansion thresholds are breached.

5. **event_day_only_fade**
   - Use only in tightly defined post-event windows and only if event volatility normalizes.
   - Must automatically disable if execution quality deteriorates.

6. **event_day_no_trade**
   - A valid playbook representing disciplined inactivity.
   - Should override all others when event risk, spread instability, or system health risk is too high.
   - Initial trigger policy should be explicit:
     - automatically eligible on configured Tier-1 macro event sessions such as CPI, NFP, and FOMC rate decision windows,
     - may also activate on configured Fed-chair / major policy speech sessions if enabled in calendar config,
     - activates at session start for known event sessions and may activate dynamically intraday if execution quality or bot health degrades sharply,
     - defaults to blocking new entries during the configured blackout window,
     - may optionally force flatten of existing positions if the configured event policy says positions cannot be carried into the event minute.

### Initial blackout policy for Tier-1 events
The v1 config should define:
- which event types are Tier-1,
- pre-event blackout duration,
- post-event cooldown duration,
- whether existing positions may be held through the event,
- whether re-entry requires normalized spread / latency conditions after the event.

### Optional futures-specific additions after v1 baseline
7. **overnight_inventory_correction**
8. **opening_range_fail**
9. **trend_day_late_pullback**
10. **liquidation_break_then_reclaim**

---

# 8. Risk constitution for futures

## 8.1 Hardcoded risk rules

These must remain code-level or hard-rules YAML level rules, not soft preferences.

Required hard rules:
- max daily loss halt
- max session loss halt
- max consecutive loss gate
- max open positions
- max total open size by phase
- no new entries during broker/data unhealthy state
- no new entries in stale/expired contract
- no entries during configured event blackout window
- force flatten on emergency command
- force flatten on configured end-of-session policy
- duplicate order prevention
- trade quantity must be integer and positive
- stop must exist before or atomically with entry where broker semantics allow

## 8.2 Sizing requirements

Sizing must be driven by:
- account risk budget
- instrument tick value
- stop distance in ticks
- current phase
- market-state trade mode
- playbook confidence
- execution quality
- bot health score
- recent drawdown state


## 8.2a Futures account and margin guardrails

The risk layer must explicitly track:
- allowed instruments by account phase,
- max contracts per instrument,
- micros vs minis enablement state,
- intraday margin assumptions used by the system,
- emergency behavior if broker-reported account state becomes inconsistent with local expectations.

Margin-aware limits must never replace hard dollar-loss stops, but they should be used to prevent accidental oversizing or product drift.

## 8.3 Phase-based size rules

### Student
- live trading limited to micros only
- fixed maximum quantity per instrument
- fixed max daily trades
- no autonomous playbook activation
- no autonomous rule changes

### Apprentice
- micros remain default
- selective mini enablement only if competency gates are met
- dynamic risk budget allowed within bounded caps
- controlled experiment mode allowed

### Autonomous
- can manage playbook selection and risk allocation within hard caps
- cannot override hard risk rules
- all live changes remain auditable and reversible

## 8.4 Performance metrics that matter
- net expectancy after fees/slippage
- max drawdown
- loss cluster behavior
- playbook win rate is secondary to expectancy
- average slippage by playbook
- profit factor by session regime
- no-trade correctness rate

---

# 9. Futures execution requirements

## 9.1 Order routing requirements
The execution layer must:
- route orders through a broker abstraction,
- implement **IBKR first** for v1 futures live/paper trading,
- support parent-child bracket relationships,
- reconcile broker state periodically,
- protect against duplicate submits,
- handle uncertain acknowledgements,
- recover from disconnects,
- re-sync open orders and positions on restart.

## 9.2 Bracket/OCO requirements
For every trade where broker semantics allow:
- create protective exits immediately,
- link target and stop via OCO semantics,
- support scale-out while preserving remaining stop,
- update remaining quantity accurately after partial fills.

## 9.3 Execution quality governance
Before and during entry, evaluate:
- spread quality,
- quote stability,
- data freshness,
- acknowledgment latency,
- fill latency,
- unusual slippage.

Possible outcomes:
- proceed full size,
- proceed reduced size,
- convert limit aggressiveness,
- skip trade,
- halt trading for quality reasons.

## 9.4 Reconciliation requirements
On startup and periodically:
- fetch open positions,
- fetch open orders,
- match local vs broker state,
- detect orphans,
- freeze new entries if reconciliation mismatch exists,
- allow safe manual resolution with audit trail.

---

# 10. Futures market-state requirements

## 10.1 Required state taxonomy
- trending
- range
- event_day
- low_vol
- high_vol
- transitional
- no_trade

## 10.2 Futures-specific feature set
The classifier should begin with deterministic features such as:
- overnight range size
- overnight inventory direction
- gap vs prior settle
- distance from prior day high/low
- distance from overnight high/low
- opening range extension or failure
- realized volatility bucket
- intraday trend slope proxy
- breadth or correlated index confirmation
- event window flag
- spread/latency quality flag
- contract rollover proximity
- session exception / holiday flag
- broker or exchange maintenance proximity flag

## 10.3 Trade modes
Classifier output must include:
- `full`
- `reduced`
- `defensive`
- `blocked`

---

# 11. Dashboard & operator requirements

The dashboard must become futures-native.

## 11.1 Required screens
- live session overview
- current market state
- active contract / rollover status
- eligible playbooks
- risk budget and allocation
- positions / orders / brackets
- execution quality panel
- bot health panel
- session journal
- retrospection / experiment review

## 11.2 Required futures widgets
- active contract and next contract
- tick value / point value card
- session clock with Globex and RTH tags
- event blackout countdown
- risk in ticks / points / dollars
- flatten-all control with audit confirmation

## 11.3 Operator permissions
- acknowledge alerts
- halt entries
- flatten positions
- disable playbooks
- switch session mode to paper/observe-only
- approve experiment promotion

---

# 12. Testing and validation philosophy

Every phase must include:
- unit tests,
- integration tests,
- replay tests,
- restart/recovery tests,
- broker-reconciliation tests,
- dashboard/API smoke tests,
- acceptance checklist.

The system is not ready for live capital unless it passes both functional and operational tests.

---

# 13. Delivery plan

Build this in phases.

## Phase sequence
- Phase 0 — Baseline hardening + futures scope definition
- Phase 1 — Futures domain model + broker/data abstractions
- Phase 2 — Market State Engine (futures features)
- Phase 3 — Playbook Registry + resolver
- Phase 4 — Risk Budget Engine (futures sizing)
- Phase 5 — Execution Engine + bracket/OCO + reconciliation
- Phase 6 — Execution Quality + Bot Health governance
- Phase 7 — Dashboard/API + reporting expansion
- Phase 8 — Experiment Engine + competence-gated rollout

---

# PHASE 0 — BASELINE HARDENING + FUTURES SCOPE DEFINITION

## Goal
Prepare the current codebase to support futures without breaking the existing architecture.

---

## Task 0.1 — Define the futures v1 product scope

### Context
The project must not become another broad “supports everything” bot. Futures v1 needs narrow boundaries.

### Prerequisites
- Access to the current SELF.CLONE / TradeOS repo and systemdocs.
- Existing deployment pipeline understood.

### Detailed development instructions
- Create a new doc: `docs/futures_scope_v1.md`.
- Lock v1 instrument scope to MES and MNQ.
- State clearly whether v1 is paper-only, simulated replay, or micro live mode.
- Define supported session style for v1:
  - RTH only, or
  - RTH + specific Globex windows.
- Define what “flat by end of day” means for futures.
- Define whether event blackout is mandatory for CPI/FOMC/NFP.
- Document broker priority order for futures support.

### Validation / acceptance criteria
- Scope document exists and is explicit.
- v1 scope excludes unsupported instruments and features.
- Team can answer “what is out of scope” without ambiguity.

### Testing
- Documentation review checklist.
- Scope sign-off before code work begins.

---


## Task 0.1a — Commit to broker and paper/live connectivity model

### Context
The architecture should remain adapter-based, but v1 implementation needs a named broker and connectivity path.

### Prerequisites
- Task 0.1 complete.

### Detailed development instructions
- Document **IBKR as the v1 futures broker**.
- Document IB Gateway as the primary runtime connectivity path for paper and early live trading.
- Map the current operational deployment pattern into the future `BrokerAdapter` interface.
- Define which broker concerns stay inside the adapter:
  - contract lookup
  - order submission / cancel / modify
  - order status events
  - fill events
  - position snapshot
  - reconciliation snapshot
- Explicitly note that later brokers may be evaluated only behind the same adapter contract.

### Validation / acceptance criteria
- Broker choice is explicit in docs and config.
- Developers can implement Phase 1 without guessing the broker semantics.

### Testing
- Documentation review.
- Config smoke test for broker selection.

---

## Task 0.1b — Define replay data strategy and harness boundary

### Context
Replay cannot remain abstract because later phases depend on it for validation.

### Prerequisites
- Task 0.1 complete.

### Detailed development instructions
- Create `docs/futures_replay_strategy_v1.md`.
- Define replay source, storage format, and retention assumptions.
- Decide what v1 replay uses:
  - 1-minute bars only,
  - 1-second bars where available,
  - tick data deferred or included.
- Define how event annotations and session tags are attached.
- Define the harness entry point so replay flows through the same market-state and playbook layers as live data where practical.
- Define which tests require contract-native replay versus continuous-series replay.

### Validation / acceptance criteria
- Replay source and format are explicit.
- Later phases can depend on a named replay mechanism.

### Testing
- Dry-run a sample replay through the harness.
- Documentation review and sign-off.

---

## Task 0.2 — Preserve current platform foundations

### Context
The current platform already has valuable scaffolding. Do not rebuild the stack unnecessarily.

### Prerequisites
- Existing repo builds successfully.
- Current compose setup and dashboard routing are understood.

### Detailed development instructions
- Keep the current Python engine + FastAPI + React + Postgres + Redis deployment model.
- Keep immutable audit logging.
- Keep scheduler-driven orchestration.
- Keep live-path AI blackout principle.
- Add a new product mode: `TRADING_DOMAIN=futures`.
- Introduce feature flags for `stocks_options` vs `futures` if temporary coexistence is needed.

### Validation / acceptance criteria
- Existing services still build.
- New domain flag does not break current app startup.
- No journal app routing is affected.

### Testing
- Compose smoke test.
- `/health` smoke test.
- Config-loading unit test.

---

## Task 0.3 — Finish current live-trading hardening items before futures rollout

### Context
Future autonomy is worthless if the current operational base is still missing core live-safety items.

### Prerequisites
- Current checklist items identified.

### Detailed development instructions
Complete or explicitly defer with rationale:
- CSRF validation on state-changing routes.
- Real dependency-backed `/health` fields.
- Docker healthchecks.
- Real dashboard ACK publish/subscribe.
- Reduced unnecessary polling when WebSocket exists.
- Real data on retrospection per-trade screen.
- Config-driven UI thresholds.
- Pagination for growing journal and memory pages.

### Validation / acceptance criteria
- Each checklist item is marked complete or deferred with rationale.
- `/health` reflects real dependencies and futures mode readiness.

### Testing
- API integration tests.
- WebSocket + Redis integration test.
- Compose healthcheck test.
- UI smoke tests.

---

# PHASE 1 — FUTURES DOMAIN MODEL + BROKER/DATA ABSTRACTIONS

## Goal
Replace options-first assumptions with futures-native contracts, orders, positions, and sessions.

---

## Task 1.1 — Build the instrument specification registry

### Context
Futures trading fails quickly if tick economics live in ad hoc strategy code.

### Prerequisites
- Phase 0 complete.
- Config and DB migration framework working.

### Detailed development instructions
- Create `engine/instruments/registry.py` and `engine/instruments/specs.yaml`.
- Define instrument specs for MES, MNQ, ES, NQ at minimum.
- Include tick size, point value, tick value, exchange, session hours, rollover convention, precision.
- Add DB table `instrument_specs` for runtime inspection and versioning.
- Implement helper APIs:
  - `get_tick_value(symbol_root)`
  - `ticks_to_dollars(symbol_root, ticks, qty)`
  - `points_to_ticks(symbol_root, points)`

### Validation / acceptance criteria
- Instrument specs load successfully at startup.
- Risk calculations derive from registry values, not hardcoded strategy constants.

### Testing
- Unit tests for tick/point/dollar conversions.
- Validation tests for malformed registry entries.

---

## Task 1.2 — Implement contract lifecycle and rollover service

### Context
A futures engine needs active-contract awareness at all times.

### Prerequisites
- Task 1.1 complete.
- Access to broker or market-data contract metadata.

### Detailed development instructions
- Create `engine/contracts/rollover_service.py`.
- Track root symbol to concrete contract mapping.
- Define configurable rollover rules.
- Use a hybrid policy:
  - earliest eligible switch date,
  - preferred auto-switch based on liquidity handoff,
  - hard stale-contract cutoff,
  - manual override with audit trail.
- Expose:
  - current active contract
  - next contract
  - rollover date/time
  - open-new-position allowed flag
  - position-management-only flag for aging contracts
- Persist rollover state to DB table `contract_lifecycle_events`.
- Prevent new entries in stale contracts.
- Support both contract-native data references and continuous analytics references.

### Suggested `contract_lifecycle_events` fields
- root_symbol
- concrete_contract
- next_contract
- event_type
- event_time
- reason_code
- auto_or_manual
- operator_id if manual
- metadata_json

### Validation / acceptance criteria
- Active contract resolves correctly.
- Historical positions preserve concrete contract symbol.
- Root-symbol analytics still aggregate properly.

### Testing
- Unit tests for quarterly rollover examples.
- Edge-case tests near expiry.
- Replay test spanning rollover boundary.

---

## Task 1.3 — Create normalized futures order and position models

### Context
The current models are too options-oriented.

### Prerequisites
- Tasks 1.1 and 1.2 complete.

### Detailed development instructions
- Add enums for side, session tag, order intent, reconciliation status, bracket state.
- Update DB migrations for:
  - futures orders
  - positions
  - brackets / child orders
  - reconciliation snapshots
- Create Pydantic schemas for futures order intents and fills.
- Ensure partial-fill and scale-out support exists.

### Validation / acceptance criteria
- Orders and positions support futures semantics cleanly.
- Partial fills and remaining quantity are represented directly.

### Testing
- Schema tests.
- Migration tests on fresh and existing DB.
- Partial-fill unit tests.

---

## Task 1.4 — Introduce broker and market-data abstraction for futures

### Context
The engine should not hard-bind all logic to one broker implementation.

### Prerequisites
- Task 1.3 complete.

### Detailed development instructions
- Create interfaces:
  - `BrokerAdapter`
  - `MarketDataAdapter`
  - `CalendarAdapter`
- Support required futures methods:
  - fetch contracts
  - fetch top of book / last trade
  - submit/cancel/modify order
  - fetch open positions/orders
  - subscribe to fills / order updates
  - fetch historical bars
- Implement first broker adapter for **IBKR**.
- Keep the adapter contract generic even though v1 execution is IBKR-first.
- Keep adapter boundaries narrow and tested.

### Validation / acceptance criteria
- Execution engine depends on interfaces, not broker-specific calls.
- A paper adapter or simulation adapter can be swapped in.

### Testing
- Mock adapter tests.
- Broker sandbox/paper integration tests.
- Disconnect/reconnect tests.

---

# PHASE 2 — MARKET STATE ENGINE (FUTURES FEATURES)

## Goal
Make session and market-state classification the first decision layer.

---

## Task 2.1 — Define futures session taxonomy and feature contract

### Context
A futures bot must understand the difference between overnight, open, trend day, event day, and no-trade conditions.

### Prerequisites
- Phase 1 complete.

### Detailed development instructions
Create `docs/futures_market_state_taxonomy.md` and `engine/market_state/contracts.py`.

Add an explicit session-window table in config for index futures (ET):
- Globex overnight: 6:00 PM – 9:00 AM
- Pre-open: 9:00 AM – 9:30 AM
- Opening drive: 9:30 AM – 10:15 AM
- Mid-morning: 10:15 AM – 11:30 AM
- Lunch: 11:30 AM – 1:00 PM
- Afternoon: 1:00 PM – 3:30 PM
- Settlement / close window: 3:30 PM – 4:00 PM
- Post-close / maintenance transition: 4:00 PM – 6:00 PM

Also define exchange-calendar override behavior for:
- holidays,
- half-days,
- Sunday reopen / holiday reopen,
- exchange maintenance exceptions.

Minimum state labels:
- TRENDING
- RANGE
- EVENT_DAY
- LOW_VOL
- HIGH_VOL
- TRANSITIONAL
- NO_TRADE

Minimum features:
- overnight range
- overnight inventory direction
- gap vs prior settle
- opening range behavior
- first-hour extension quality
- realized volatility bucket
- breadth / correlated index confirmation
- event flag
- spread / latency health flag
- rollover proximity flag

### Validation / acceptance criteria
- Feature schema is explicit and versioned.
- Missing data defaults to safe state.

### Testing
- Unit tests for feature normalization.
- Edge-case tests for missing/incomplete feed data.

---

## Task 2.2 — Implement deterministic market-state classifier

### Context
V1 must stay rules-based and auditable.

### Prerequisites
- Task 2.1 complete.

### Detailed development instructions
- Implement classifier service returning:
  - regime
  - confidence
  - trade_mode
  - reason_codes
- Persist snapshots every 5–15 minutes and on major state changes.
- Add no-trade logic for poor data quality, event risk, or severe spread instability.

### Validation / acceptance criteria
- Same inputs always produce same classification.
- Trade mode can block downstream entries.

### Testing
- Replay tests on labeled historical sessions.
- Threshold boundary tests.

---

## Task 2.3 — Wire market state into all downstream decision paths

### Context
The classifier matters only if it can stop trading.

### Prerequisites
- Task 2.2 complete.

### Detailed development instructions
- Add market-state snapshot reference to trade decisions.
- Suppress ineligible playbooks before trigger evaluation.
- Expose current market state in dashboard and WebSocket event stream.

### Validation / acceptance criteria
- Every decision references the state used.
- Invalid state prevents entry even if a trigger appears valid.

### Testing
- Integration test: trigger valid but blocked state => no entry.
- API + WebSocket tests.

---

# PHASE 3 — PLAYBOOK REGISTRY + RESOLVER

## Goal
Move from raw rule piles to named, measurable futures playbooks.

---

## Task 3.1 — Build the canonical playbook registry

### Context
A scalable trading engine needs stable playbook identities.

### Prerequisites
- Phase 2 complete.

### Detailed development instructions
- Create `engine/playbooks/registry.py`.
- Store active playbooks in DB and version-controlled YAML.
- Seed v1 playbooks:
  - trend_continuation_pullback
  - opening_drive_continuation
  - failed_breakout_reversal
  - range_rejection_scalp
  - event_day_only_fade
  - event_day_no_trade
- Every playbook must declare allowed states, invalid states, session windows, stop model, target model, and max attempts.
- `event_day_no_trade` must also declare:
  - Tier-1 event triggers,
  - blackout window before event,
  - cooldown window after event,
  - whether open positions may be carried through the event,
  - whether bot-health or execution-quality deterioration can activate it dynamically intraday.

### Validation / acceptance criteria
- Playbooks have stable IDs and versions.
- Registry round-trips cleanly between DB and YAML.

### Testing
- Schema tests.
- Round-trip tests.
- Version bump tests.

---

## Task 3.2 — Map legacy setup concepts into futures playbooks

### Context
If you keep every old setup as-is, you recreate the same complexity problem.

### Prerequisites
- Task 3.1 complete.
- Representative historical plans and notes available.

### Detailed development instructions
- Review legacy setup names.
- Merge duplicates aggressively into the canonical futures playbooks.
- Create a mapping layer from old setup tags to new playbook codes.
- Document which legacy setups are retired.

### Validation / acceptance criteria
- Legacy ideas map cleanly to a smaller registry.
- Duplicate logic is reduced.

### Testing
- Migration tests with representative old plans.
- Manual review of mapping output.

---

## Task 3.3 — Build the playbook eligibility resolver

### Context
A playbook can exist and still be ineligible right now.

### Prerequisites
- Tasks 3.1 and 3.2 complete.

### Detailed development instructions
- Implement resolver inputs:
  - market state
  - session window
  - event flags
  - bot health
  - open exposure
  - contract health
- In Phase 3, allow temporary safe defaults for dependencies that mature later:
  - `bot_health = HEALTHY` when the health governor is not yet live,
  - `open_exposure` from current position snapshot and risk caps only,
  - both stubs must be clearly marked and replaced when later phases are complete.
- Resolver outputs:
  - eligible playbooks
  - suppressed playbooks
  - reason codes
  - ranking
- Ensure `event_day_no_trade` can override all others.

### Validation / acceptance criteria
- Every suppressed playbook has a reason code.
- Only eligible playbooks reach trigger evaluation.

### Testing
- Unit tests per playbook.
- Replay tests across trend/range/event sessions.

---

# PHASE 4 — RISK BUDGET ENGINE (FUTURES SIZING)

## Goal
Make risk dynamic but bounded.

---

## Task 4.1 — Implement session-level and daily risk budgeting

### Context
Futures can scale risk too quickly if sizing is not grounded in tick economics.

### Prerequisites
- Phase 3 complete.
- Instrument registry available.

### Detailed development instructions
- Build `engine/risk/budget_engine.py`.
- Inputs:
  - account equity
  - daily loss cap
  - instrument tick value
  - stop distance in ticks
  - phase
  - market-state trade mode
  - playbook confidence
  - current drawdown state
  - bot health
- Outputs:
  - allowed qty
  - max loss per trade
  - commission estimate
  - trade allowed / reduced / blocked
- Deduct estimated commissions and expected slippage when evaluating whether a small-size trade still clears minimum expectancy / utility thresholds.

### Validation / acceptance criteria
- All quantity outputs are explainable from inputs.
- Risk can be reduced automatically when health or execution degrades.

### Testing
- Unit tests for tick-to-dollar sizing.
- Boundary tests for qty rounding and min/max limits.

---

## Task 4.2 — Add phase-based progression rules for micros to minis

### Context
Scaling from micro to mini contracts should be earned, not manually improvised.

### Prerequisites
- Task 4.1 complete.

### Detailed development instructions
- Define progression gates such as:
  - minimum sample size
  - acceptable drawdown
  - execution quality threshold
  - reconciliation reliability
  - plan / playbook discipline score
- Store readiness scores in `phase_readiness_scores`.
- Default live trading to micros until gates are met.

### Validation / acceptance criteria
- Mini contract eligibility is blocked until gates pass.
- Promotion and demotion logic are auditable.

### Testing
- Unit tests for readiness scoring.
- Integration tests for promotion/demotion scenarios.

---

## Task 4.3 — Add no-trade success metrics

### Context
A disciplined futures system must be rewarded for staying flat when appropriate.

### Prerequisites
- Task 4.1 complete.

### Detailed development instructions
- Add skip categories:
  - blocked_by_market_state
  - blocked_by_event_window
  - blocked_by_execution_quality
  - blocked_by_bot_health
  - blocked_by_risk_budget
- Track skip correctness in session review.

### Validation / acceptance criteria
- Session reports include no-trade outcomes.
- Skip reasons are visible in dashboard and exports.

### Testing
- Reporting tests.
- Replay tests that produce intentional no-trade days.

---

# PHASE 5 — EXECUTION ENGINE + BRACKET/OCO + RECONCILIATION

## Goal
Create a futures-native execution core.

---

## Task 5.1 — Implement futures order router and intent model

### Context
The engine needs a consistent way to express market, limit, stop, and bracket intents.

### Prerequisites
- Phase 4 complete.

### Detailed development instructions
- Create `engine/execution/order_router.py`.
- Support normalized order intents and broker translations.
- Include duplicate prevention and client-order-id idempotency.
- Distinguish submit time, ack time, fill time, and cancel time.
- Implement explicit stale-ack handling:
  - configurable acknowledgment timeout,
  - immediate broker status query when timeout is breached,
  - local state freeze to prevent duplicate resubmission of the same intent,
  - escalation to reconciliation-required state if broker truth remains uncertain.

### Validation / acceptance criteria
- One strategy intent maps deterministically to broker order shape.
- Duplicate submit protection exists.

### Testing
- Unit tests for order translation.
- Integration tests with mock broker.

---

## Task 5.2 — Implement bracket/OCO and partial management

### Context
Futures trade management is not complete without linked exits and partials.

### Prerequisites
- Task 5.1 complete.

### Detailed development instructions
- Build parent-child order model.
- Create bracket manager for stop + target.
- Support partial exits and stop quantity updates.
- Preserve remaining risk after scale-outs.

### Validation / acceptance criteria
- Child orders reflect remaining quantity accurately.
- Partial fill handling is correct and auditable.

### Testing
- Unit tests for partial fills.
- Simulated bracket lifecycle tests.

---

## Task 5.3 — Implement reconciliation and restart recovery

### Context
A futures engine must survive disconnects and restarts safely.

### Prerequisites
- Tasks 5.1 and 5.2 complete.

### Detailed development instructions
- On startup, fetch broker orders and positions.
- Compare local DB vs broker truth.
- Flag orphan positions and orders.
- Freeze new entries on mismatch until resolved.
- Provide operator workflow for safe recovery.

### Validation / acceptance criteria
- Restart recovery works without silent drift.
- New entries are blocked on unresolved mismatch.

### Testing
- Restart/reconnect tests.
- Simulated orphan-order tests.
- Manual recovery drill.

---

# PHASE 6 — EXECUTION QUALITY + BOT HEALTH GOVERNANCE

## Goal
Make the bot self-protective when trading conditions or system conditions degrade.

---

## Task 6.1 — Build execution quality service

### Context
Many futures strategies fail at the fill layer, not the signal layer.

### Prerequisites
- Phase 5 complete.

### Detailed development instructions
- Track per-order quality metrics:
  - spread at decision
  - fill latency
  - slippage vs decision reference
  - slippage vs midpoint if available
  - adverse excursion after fill
- Grade each order quality.
- Feed the quality grade into future sizing and eligibility decisions.

### Validation / acceptance criteria
- Every filled order has an execution quality record.
- Quality degradation can reduce or block new entries.

### Testing
- Unit tests for slippage calculations.
- Replay tests with injected bad-fill scenarios.

---

## Task 6.2 — Build bot health governor

### Context
A real autonomous system knows when it is unhealthy.

### Prerequisites
- Task 6.1 complete.

### Detailed development instructions
- Monitor:
  - data freshness
  - disconnect rate
  - broker ack failures
  - DB latency
  - Redis/pubsub health
  - reconciliation mismatches
  - repeated rejects
- Start with a penalty-based health model:
  - each unhealthy signal contributes configured penalty points,
  - penalty weights live in config,
  - score resets or decays according to policy.
- Default health tiers:
  - Healthy: 0–20 => proceed normally
  - Degraded: 21–50 => reduce size
  - Critical: 51–80 => block new entries
  - Emergency: 81+ => flatten all
- Drive actions:
  - alert only
  - reduce size
  - block entries
  - flatten all

### Validation / acceptance criteria
- Health state is visible in dashboard.
- Health rules can halt trading before catastrophic drift.

### Testing
- Fault injection tests.
- Dependency outage tests.
- Health score threshold tests.

---

# PHASE 7 — DASHBOARD / API / REPORTING EXPANSION

## Goal
Expose futures-specific state clearly to the operator.

---

## Task 7.1 — Build futures-native dashboard screens

### Context
The dashboard must show the actual futures operating model, not an options-centered view.

### Prerequisites
- Phase 6 complete.

### Detailed development instructions
Add or update screens for:
- market state
- active contract / rollover
- eligible playbooks
- risk budgets
- positions / brackets
- execution quality
- bot health
- session journal
- experiment review

### Validation / acceptance criteria
- Operator can answer “what is the bot doing and why?” from dashboard alone.

### Testing
- UI smoke tests.
- WebSocket live update tests.
- Snapshot tests.

---

## Task 7.2 — Add futures exports and reporting

### Context
The journal must support serious futures review.

### Prerequisites
- Task 7.1 complete.

### Detailed development instructions
Add exports for:
- trade-by-trade CSV
- playbook summary
- session summary
- slippage summary
- skip reason summary
- contract usage / rollover summary

### Validation / acceptance criteria
- Reports are consumable for manual review and downstream analysis.

### Testing
- CSV export tests.
- Reporting aggregation tests.

---

# PHASE 8 — EXPERIMENT ENGINE + COMPETENCE-GATED ROLLOUT

## Goal
Allow learning and promotion without unsafe self-mutation.

---

## Task 8.1 — Implement experiment engine

### Context
The system should learn through governed experiments, not impulsive rule edits.

### Prerequisites
- Phase 7 complete.

### Detailed development instructions
- Create experiment objects with:
  - experiment code
  - hypothesis
  - affected playbook
  - target metric
  - baseline window
  - test window
  - stop criteria
  - success criteria
- Route all debate proposals into:
  - discard
  - observe
  - experiment

### Validation / acceptance criteria
- No playbook logic change reaches live without an experiment path or explicit operator override.

### Testing
- Experiment lifecycle tests.
- Audit trail tests.

---

## Task 8.2 — Define rollout ladder for futures live deployment

### Context
Autonomy should expand only through evidence.

### Prerequisites
- Task 8.1 complete.

### Detailed development instructions
Define rollout stages such as:
1. historical replay only
2. paper trading with live data
3. micro live with 1 contract max
4. micro live with bounded scaling
5. selective mini enablement
6. broader autonomous mode within hard caps

For each stage, define:
- gating metrics
- minimum sample size
- max daily loss
- allowed playbooks
- rollback triggers

### Validation / acceptance criteria
- Rollout ladder is explicit and measurable.
- Demotion conditions exist as clearly as promotion conditions.

### Testing
- Readiness score tests.
- Dry-run promotion/demotion exercises.

---

# 14. Recommended repo additions

Add these modules or equivalents:

```text
engine/
  instruments/
    registry.py
    specs.yaml
  contracts/
    rollover_service.py
  market_state/
    contracts.py
    features.py
    classifier.py
    snapshot_writer.py
  playbooks/
    registry.py
    resolver.py
  execution/
    order_router.py
    bracket_manager.py
    reconcile.py
  quality/
    execution_quality.py
  health/
    governor.py
  experiments/
    service.py
```

Add new docs:
- `docs/futures_scope_v1.md`
- `docs/futures_market_state_taxonomy.md`
- `docs/futures_playbook_registry.md`
- `docs/futures_risk_constitution.md`
- `docs/futures_rollout_ladder.md`

---

# 15. Final guidance

The futures-friendly version of TradeOS should evolve like this:

- keep the current discipline shell,
- remove options-first assumptions,
- make market state the first-class brain,
- express trading ideas as playbooks,
- size everything from tick economics,
- treat execution quality as part of the strategy,
- and promote autonomy only through competence gates.

That is the right path from “rule-following bot” to a genuine futures trading operating system.
