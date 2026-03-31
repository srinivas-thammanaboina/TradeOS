# TradeOS Development Blueprint v1

> Formerly **SELF.CLONE**. This document is the forward-looking development plan for evolving the current selfclone codebase into a real trading operating system.
>
> This plan is intentionally based on the current SELF.CLONE repo/docs shape: Python engine, FastAPI API layer, React dashboard, Postgres, Redis, internal Docker/nginx deployment, deterministic contract selection, strict AI boundary outside the live hot path, scheduler-driven orchestration, and the existing live-trading checklist.

---

## 1. Product intent

TradeOS is not "another setup bot." It is a **trading operating system** with five permanent responsibilities:

1. classify market state,
2. select allowed playbooks,
3. allocate risk,
4. execute with quality controls,
5. learn only through governed experiments.

The current SELF.CLONE system already has a strong execution and discipline shell. This blueprint keeps that shell and adds the missing decision layers above it.

---

## 2. Existing foundation to preserve

Do not rewrite these unless absolutely necessary:

- strict no-AI live execution hot path,
- hardcoded risk rules above AI or debate outputs,
- deterministic contract selection,
- plan approval / precondition flow,
- immutable decision log + audit trail,
- Redis event bus + FastAPI WebSocket dashboard feed,
- Postgres as source of truth,
- Student / Apprentice / Autonomous phase model,
- retrospection + debate engine as governed learning pathways.

The objective is **not** to replace the current engine. The objective is to add the missing market-state, playbook, budgeting, and governance layers.

---

## 3. Architecture target

### 3.1 New high-level flow

```text
Data ingest
  -> Market State Engine
  -> Playbook Resolver
  -> Risk Budget Engine
  -> Signal / Trigger Evaluation
  -> Expression Selector
  -> Execution Engine
  -> Execution Quality Governor
  -> Journaling / Retrospection / Experiments
  -> Dashboard / Operator Controls
```

### 3.2 Core design rule

Every trade must be explainable in this order:

1. what market state the system believed it was in,
2. which playbook became eligible,
3. why this playbook was allowed now,
4. what risk budget was allocated,
5. why this instrument/contract was chosen,
6. how execution quality behaved,
7. whether the result should change behavior in the future.

---

## 4. Delivery strategy

Build this in phases. Do **not** jump directly to autonomy.

### Phase sequence

- Phase 0 — Baseline hardening and rename
- Phase 1 — Market State Engine
- Phase 2 — Playbook Registry and resolver
- Phase 3 — Risk Budget Engine
- Phase 4 — Execution Quality and bot health governance
- Phase 5 — Experiment Engine and review system upgrade
- Phase 6 — Dashboard/API/data model expansion
- Phase 7 — Competence gates and controlled rollout

---

# PHASE 0 — BASELINE HARDENING AND REPOSITIONING

## Goal
Stabilize the current SELF.CLONE foundation, finish known live blockers, and prepare the repo for the new architecture without breaking the existing engine/dashboard split.

---

## Task 0.1 — Rebrand SELF.CLONE to TradeOS in a controlled way

### Context
The name "self clone" sounds like imitation. The product direction is now closer to a disciplined operating system than a personal rule copy.

### Prerequisites
- Current repo builds successfully.
- Existing dashboard routing and deployment scripts are working.
- Existing journal app routing is understood so subdomain changes do not affect it.

### Detailed development instructions
- Keep the repository name unchanged initially unless you explicitly want to rename the GitHub repo later.
- Introduce a **product-level naming layer** first:
  - dashboard title,
  - API metadata title,
  - docs title,
  - deployment labels,
  - log prefixes,
  - health payload branding.
- Add a `PRODUCT_NAME=TradeOS` setting in config and expose it via `/health` and `/api/config/dashboard`.
- Create a migration-safe naming strategy:
  - code package names may stay `selfclone` temporarily,
  - UI and docs should say `TradeOS`.
- Update top-level docs:
  - `docs/bot_principles.md`
  - `docs/deployment_notes.md`
  - `docs/dashboard_user_flows.md`
- Add a short note: `TradeOS (formerly SELF.CLONE)` in documentation for at least one release cycle.

### Validation / acceptance criteria
- UI shows TradeOS consistently.
- API metadata and `/health` include the new product name.
- No route, import, or docker naming regressions occur.
- Existing journal deployment remains untouched.

### Testing
- Smoke test dashboard load.
- Smoke test `/health`.
- Smoke test deployment script in dev/staging.
- Snapshot test on key UI headings.

---

## Task 0.2 — Finish all known live-trading checklist blockers first

### Context
Before adding new intelligence, clear the baseline live blockers already documented.

### Prerequisites
- Current codebase checked out.
- Access to the live checklist and current code review notes.
- Working local or droplet-like environment.

### Detailed development instructions
Implement and verify the current unresolved baseline items:
- CSRF token header validation on state-changing routes.
- `/health` must report real dependencies, not hardcoded values.
- Docker `healthcheck` directives for engine and dashboard.
- Real dashboard ACK pub/sub behavior instead of stub response.
- Reduce aggressive polling where WebSocket is already available.
- Wire the Retrospection trade tab to real data.
- Move dashboard constants out of hardcoded UI components.
- Add pagination to journal and memory insights pages.

Do not mix these fixes into future-phase branches. Land them as a baseline stabilization PR first.

### Validation / acceptance criteria
- The checklist items above are either completed or explicitly marked deferred with rationale.
- `/health` reflects true DB, Redis, broker, market-open, and active-plan state.
- Dashboard reacts to publish/ack events through Redis rather than fake success values.
- No unbounded journal/memory queries remain in UI flows.

### Testing
- API integration tests for CSRF validation.
- WebSocket + Redis integration test for publish/ack flow.
- Compose healthcheck test.
- Pagination API tests.
- Manual UI confirmation on Retrospection and Journal screens.

---

## Task 0.3 — Add forward-compatible schema migrations for new engine layers

### Context
The current DB already includes sessions, plans, execution, rules, memory, retrospectives, debates, and operator actions. The next version needs market-state, playbook, experiment, and execution-quality tables.

### Prerequisites
- Existing migrations run cleanly.
- Migration runner is idempotent.
- DB backup strategy exists.

### Detailed development instructions
Create additive migrations only. Do not rewrite old tables.

Add these new tables:
- `market_state_snapshots`
- `playbooks`
- `playbook_versions`
- `playbook_stats_daily`
- `playbook_eligibility_events`
- `risk_budgets`
- `risk_allocations`
- `execution_quality`
- `anomaly_events`
- `phase_readiness_scores`
- `experiments`
- `experiment_runs`
- `experiment_observations`

Recommended minimum columns:

#### `market_state_snapshots`
- `id`, `session_id`, `snapshot_time`, `regime`, `volatility_state`, `breadth_state`, `event_state`, `trend_state`, `confidence`, `features_json`, `trade_mode`

#### `playbooks`
- `id`, `playbook_code`, `name`, `status`, `description`, `valid_regimes`, `invalid_regimes`, `time_windows_json`, `requires_event_filter`, `created_at`

#### `playbook_versions`
- `id`, `playbook_id`, `version`, `logic_summary`, `entry_rules_json`, `exit_rules_json`, `sizing_policy_json`, `created_by`, `created_at`

#### `execution_quality`
- `id`, `session_id`, `decision_id`, `order_id`, `symbol`, `quote_age_ms`, `spread_at_decision`, `spread_at_fill`, `mid_at_decision`, `fill_price`, `slippage_vs_mid`, `slippage_vs_mark`, `fill_latency_ms`, `adverse_excursion_30s`, `quality_grade`, `created_at`

#### `experiments`
- `id`, `experiment_code`, `title`, `hypothesis`, `target_metric`, `baseline_definition`, `success_criteria`, `stop_criteria`, `status`, `created_at`

#### `phase_readiness_scores`
- `id`, `session_id`, `phase_candidate`, `plan_accuracy_score`, `execution_reliability_score`, `risk_discipline_score`, `slippage_score`, `system_health_score`, `overall_score`, `computed_at`

Add indexes for `session_id`, `snapshot_time`, `playbook_code`, `status`, and frequently filtered time columns.

### Validation / acceptance criteria
- New migrations are additive and idempotent.
- Old engine behavior still works after migration.
- New tables support querying by session and by day without full scans.
- Rollback documentation exists even if migrations are forward-only.

### Testing
- Migration test on fresh DB.
- Migration test on populated DB snapshot.
- Query-plan check for key indexes.
- Regression test for old read/write paths.

---

# PHASE 1 — MARKET STATE ENGINE

## Goal
Make market-state classification the first decision layer above the current plan/execution shell.

---

## Task 1.1 — Define the state taxonomy and feature contract

### Context
The system cannot become autonomous if it does not first decide what kind of day/session it is trading.

### Prerequisites
- Phase 0 migrations landed.
- Existing session model and plan model understood.
- Market data ingestion for underlyings already available.

### Detailed development instructions
Create a formal `market_state` module with a frozen feature contract.

Minimum first-pass taxonomy:
- `TRENDING`
- `RANGE`
- `EVENT_DAY`
- `LOW_VOL`
- `HIGH_VOL`
- `TRANSITIONAL`
- `NO_TRADE`

Define first-pass features in a documented schema:
- opening gap size,
- opening range behavior,
- premarket range compression/expansion,
- ATR regime,
- realized volatility bucket,
- breadth bucket,
- distance from key levels,
- trend slope proxy,
- event calendar flags,
- liquidity/spread quality flag.

Create:
- `engine/market_state/features.py`
- `engine/market_state/models.py`
- `engine/market_state/contracts.py`
- `docs/market_state_taxonomy.md`

Do not use AI here. This layer must be deterministic.

### Validation / acceptance criteria
- Feature schema is explicit and versioned.
- The engine can produce a normalized feature object at a configured cadence.
- State labels are finite and documented.
- Unknown/insufficient-data state defaults to `NO_TRADE` or `TRANSITIONAL`.

### Testing
- Unit tests for feature normalization.
- Edge-case tests for missing data.
- Timezone/session-boundary tests.
- Schema serialization/deserialization tests.

---

## Task 1.2 — Build the market-state classifier service

### Context
This service converts feature snapshots into a state decision and confidence score.

### Prerequisites
- Task 1.1 complete.
- Data feed reliability measured.

### Detailed development instructions
Implement:
- `engine/market_state/classifier.py`
- `engine/market_state/snapshot_writer.py`

Classifier output:
- `regime`
- `confidence`
- `trade_mode` (`full`, `reduced`, `defensive`, `blocked`)
- `reason_codes`

Version 1 should be rules-based, not ML.

Example rules:
- strong directional trend + healthy spreads + no major event collision -> `TRENDING`, `full`
- compressed range + poor expansion + two-sided rotation -> `RANGE`, `reduced`
- major macro event window active -> `EVENT_DAY`, `defensive` or `blocked`
- poor data quality or spread instability -> `NO_TRADE`, `blocked`

Persist snapshots every 5-15 minutes and on major state changes.

### Validation / acceptance criteria
- A snapshot is written at the configured cadence.
- Classifier decisions are reproducible from the same input features.
- Trade mode can block downstream entry evaluation.
- Reason codes are human-readable enough for dashboard display.

### Testing
- Unit tests on labeled synthetic sessions.
- Replay tests using historical intraday sessions.
- Mutation tests to confirm state changes when feature thresholds cross.

---

## Task 1.3 — Wire market state into plan and execution gating

### Context
State classification is useless unless it controls what the bot is allowed to do.

### Prerequisites
- Task 1.2 complete.
- Existing `ExecutablePlan` and risk checks working.

### Detailed development instructions
- Add `market_state_snapshot_id` references to trade decisions.
- Gate playbook eligibility and entry checks through the latest state.
- Add state-aware skip reasons such as:
  - `blocked_by_market_state`
  - `reduced_by_market_state`
  - `playbook_invalid_for_state`
- Expose latest market state via API and dashboard.
- Add state change events to Redis/WebSocket stream.

### Validation / acceptance criteria
- Every trade decision references the state snapshot used at decision time.
- State can suppress trading before trigger evaluation.
- Dashboard shows current state, confidence, and trade mode.

### Testing
- Integration test: valid trigger but blocked state -> no entry.
- API test for state endpoint.
- WebSocket event test for state changes.

---

# PHASE 2 — PLAYBOOK REGISTRY AND RESOLVER

## Goal
Replace ad hoc setup handling with a governed library of reusable playbooks.

---

## Task 2.1 — Create the canonical Playbook Registry

### Context
The system should operate from named playbooks, not a growing pile of one-off rules.

### Prerequisites
- Phase 1 complete.
- Existing plan schema and setup schema understood.

### Detailed development instructions
Add a `playbooks` module and a versioned registry. Each playbook must include:
- code,
- name,
- narrative description,
- valid regimes,
- invalidation conditions,
- ideal time windows,
- required confirmations,
- expected hold profile,
- expected MAE/MFE,
- allowed expression types,
- execution sensitivity,
- minimum sample size for promotion.

Seed the registry with at least these examples:
- **trend_continuation_pullback**
- **opening_drive_continuation**
- **failed_breakout_reversal**
- **range_rejection_scalp**
- **event_day_only_fade**
- **event_day_no_trade**

Store definitions in both DB and version-controlled YAML/JSON so the active registry is inspectable and promotable.

### Validation / acceptance criteria
- Playbooks have stable IDs and versions.
- Playbooks can be loaded from DB and exported back to YAML/JSON.
- Every playbook declares valid and invalid regimes.
- Each playbook has a sample sufficiency field.

### Testing
- Schema tests for playbook definition files.
- Round-trip DB <-> YAML tests.
- Version bump tests.

---

## Task 2.2 — Convert current setup logic into normalized playbooks

### Context
This is the bridge from the old SELF.CLONE plan structure to the new system.

### Prerequisites
- Task 2.1 complete.
- Access to representative old plans and setup notes.

### Detailed development instructions
For each current setup type, answer:
- what playbook does it actually belong to?
- what regimes is it valid in?
- when is it explicitly invalid?
- what must be measured before it is tradeable?

Create a mapping layer:
- old plan setup -> new playbook code,
- optional per-session parameters -> playbook instance,
- priority -> eligibility rank,
- setup notes -> playbook context overrides.

Do not preserve every old setup as a new playbook. Merge duplicates aggressively.

### Validation / acceptance criteria
- Legacy setups can be mapped without losing critical meaning.
- Duplicate/near-duplicate setups are collapsed into fewer canonical playbooks.
- Plan upload/parsing still works while using the new mapping layer.

### Testing
- Migration tests using old saved plans.
- Snapshot tests for mapping results.
- Manual review with 10-20 representative plans.

---

## Task 2.3 — Build the Playbook Eligibility Resolver

### Context
A playbook may exist and still be ineligible for the current session.

### Prerequisites
- Phase 1 and Task 2.1 complete.
- Risk manager and trigger evaluator currently functional.

### Detailed development instructions
Implement `engine/playbooks/resolver.py`.

Resolver inputs:
- latest market state,
- session time,
- event flags,
- operator restrictions,
- current exposure,
- playbook registry,
- plan overrides if still in Student phase.

Resolver outputs:
- eligible playbooks,
- suppressed playbooks,
- reason codes,
- ranking.

Examples:
- `trend_continuation_pullback` eligible only in trending or transitional-to-trend states.
- `range_rejection_scalp` suppressed on strong trend expansion.
- `event_day_only_fade` allowed only in specific post-event windows.
- `event_day_no_trade` wins over all others if event conditions or execution instability thresholds are breached.

### Validation / acceptance criteria
- Resolver returns explicit reason codes for every suppressed playbook.
- Only eligible playbooks reach trigger evaluation.
- Resolver decisions are stored for audit and review.

### Testing
- Unit tests for each seeded playbook.
- Historical replay tests across trend/range/event sessions.
- Property tests for suppression precedence.

---

# PHASE 3 — RISK BUDGET ENGINE

## Goal
Move beyond fixed caps into dynamic but bounded risk allocation.

---

## Task 3.1 — Implement session-level risk budgeting

### Context
Hard risk rules stay absolute, but the system still needs a smarter allocator for how much of the daily budget is actually usable.

### Prerequisites
- Existing hard risk manager is stable.
- Market state and playbook resolver are live.

### Detailed development instructions
Create `engine/risk/budget_engine.py`.

Budget inputs:
- session state quality,
- playbook quality,
- recent drawdown,
- execution quality trend,
- event risk,
- time-of-day,
- number of already-open exposures,
- operator-imposed caps.

Budget outputs:
- `session_budget_total`
- `session_budget_remaining`
- `budget_mode` (`normal`, `reduced`, `defensive`, `blocked`)
- per-playbook max allocation,
- per-trade max size.

Important rule:
- This engine can only **reduce** risk below hardcoded caps, never override them upward.

### Validation / acceptance criteria
- Budget decisions are stored and auditable.
- Low-confidence or unstable sessions receive reduced or blocked budgets.
- Budget engine never exceeds hardcoded max daily loss or exposure caps.

### Testing
- Unit tests for budget state transitions.
- Simulation tests with drawdown and slippage deterioration.
- Invariant tests proving no hard cap violations.

---

## Task 3.2 — Add trade-level risk allocation and expression sizing

### Context
Even when a playbook is eligible, the system still needs to decide whether this specific opportunity deserves capital.

### Prerequisites
- Task 3.1 complete.
- Existing option contract selector working.

### Detailed development instructions
Implement an allocator that scores each candidate by:
- market-state confidence,
- playbook expectancy,
- trigger quality,
- liquidity/spread quality,
- remaining budget,
- correlation with open positions,
- event proximity.

Support outputs such as:
- `allocate_full`
- `allocate_half`
- `allocate_probe`
- `skip`

Keep instrument/contract selection downstream, but pass sizing boundaries into the contract selector and order router.

### Validation / acceptance criteria
- Candidate trades can be skipped purely on allocation quality even if technically valid.
- Allocation reasons are visible in decision logs.
- Sizing reflects session budget state.

### Testing
- Unit tests on allocation scoring.
- Replay tests with multiple simultaneous opportunities.
- Correlation/conflict tests when similar exposures are already open.

---

## Task 3.3 — Add no-trade success accounting

### Context
A disciplined system must count "correctly did nothing" as a success class.

### Prerequisites
- Task 3.2 complete.
- Trade decision logging already captures skips.

### Detailed development instructions
Extend decision logging so skipped trades are categorized as:
- state-blocked,
- playbook-invalid,
- budget-blocked,
- execution-quality-blocked,
- event-risk-blocked,
- confidence-too-low.

Create session metrics:
- good skips,
- bad skips,
- unnecessary trades avoided,
- no-trade day quality.

These metrics must feed phase readiness later.

### Validation / acceptance criteria
- The system can explain why it stayed flat.
- No-trade sessions are reviewable without being treated as empty data.

### Testing
- Analytics tests for skip categorization.
- Dashboard tests showing no-trade success metrics.

---

# PHASE 4 — EXECUTION QUALITY AND BOT HEALTH GOVERNANCE

## Goal
Separate good signal logic from bad execution conditions and unhealthy system conditions.

---

## Task 4.1 — Capture execution-quality telemetry for every order lifecycle

### Context
Short-horizon systems often fail because of execution decay, not signal logic alone.

### Prerequisites
- Existing order router and deterministic contract selector are stable.
- Market data timestamps are available.

### Detailed development instructions
Create `engine/execution/quality.py` and wire it into order submission/fill events.

Capture at minimum:
- quote timestamp at decision,
- quote age in milliseconds,
- bid/ask spread at decision,
- midpoint at decision,
- fill price,
- slippage vs midpoint,
- fill latency,
- spread change by fill time,
- immediate adverse excursion after fill,
- cancel/replace count,
- unknown-order-state incidents.

Write every event to `execution_quality`.

### Validation / acceptance criteria
- Every filled or rejected order has an execution-quality record.
- Unknown/retry cases are explicitly recorded.
- Slippage can be analyzed by playbook, time, and instrument.

### Testing
- Unit tests for metric calculations.
- Integration tests with mocked delayed fills.
- Retry-path tests for idempotent order handling.

---

## Task 4.2 — Build the Execution Quality Governor

### Context
Execution conditions should be able to suppress otherwise valid trades.

### Prerequisites
- Task 4.1 complete.
- Risk budget engine available.

### Detailed development instructions
Implement gating rules such as:
- spread wider than allowed for playbook,
- quote age exceeds threshold,
- repeated unknown-order-state incidents,
- fill latency exceeds playbook tolerance,
- recent slippage deterioration over rolling window.

Governor outputs:
- `allow`
- `reduce_size`
- `block_trade`
- `halt_instrument`
- `halt_system`

This governor sits between allocation and order routing.

### Validation / acceptance criteria
- Trades can be blocked solely due to execution-quality conditions.
- Rolling deterioration can reduce size before full halt.
- Decisions are visible in UI and audit logs.

### Testing
- Rolling-window tests.
- Threshold crossing tests.
- Replay tests with poor spread regimes.

---

## Task 4.3 — Add Bot Health and anomaly governance

### Context
A trading engine must know when it is operationally unhealthy.

### Prerequisites
- Existing `/health` endpoint improved in Phase 0.
- Redis, DB, data feed, and broker checks available.

### Detailed development instructions
Create `engine/health/governor.py`.

Monitor:
- data lag,
- broker connectivity,
- Redis pub/sub lag,
- DB write latency,
- quote staleness,
- reject spikes,
- reconciliation mismatches,
- repeated manual overrides,
- scheduler/job failures.

Classify anomalies by severity:
- info,
- warning,
- degrade,
- halt.

Persist all anomaly events and feed them to dashboard and readiness scoring.

### Validation / acceptance criteria
- A real anomaly event is written for each degraded dependency state.
- Severe issues can halt specific instruments or the whole engine.
- Health state is queryable historically, not just current snapshot.

### Testing
- Fault injection tests.
- Service timeout tests.
- Reconciliation mismatch tests.
- Scheduler failure simulation.

---

# PHASE 5 — EXPERIMENT ENGINE AND REVIEW SYSTEM UPGRADE

## Goal
Upgrade learning from informal review into governed experimentation.

---

## Task 5.1 — Convert reviews into structured observations

### Context
The current retrospection system is valuable, but it needs more structured outputs for future decision-making.

### Prerequisites
- Existing trade/EOD review flows working.
- AI boundary outside live hours preserved.

### Detailed development instructions
Update review pipelines so every review produces:
- structured process grade,
- structured execution grade,
- market-state fit assessment,
- playbook fit assessment,
- whether the best action was trade / skip / reduce,
- candidate hypotheses with confidence.

Write both narrative markdown and structured JSON fields.

### Validation / acceptance criteria
- Reviews remain readable by humans.
- Reviews are machine-queryable for downstream analytics.
- Hypotheses include linked playbook and state references.

### Testing
- JSON schema tests.
- Review parser tests.
- Manual quality review across sample sessions.

---

## Task 5.2 — Build the Experiment Manager

### Context
Not every hypothesis deserves immediate promotion to rules or playbooks.

### Prerequisites
- Task 5.1 complete.
- New experiment tables available.

### Detailed development instructions
Implement `engine/experiments/manager.py`.

Supported lifecycle:
- `proposed`
- `observing`
- `running`
- `paused`
- `succeeded`
- `failed`
- `rolled_back`

Every experiment must define:
- hypothesis,
- target metric,
- baseline window,
- test window,
- minimum sample size,
- promotion criteria,
- stop-loss criteria for the experiment itself.

No playbook or rule promotion should occur without an experiment or explicit operator override.

### Validation / acceptance criteria
- Debate outputs can become experiments rather than direct permanent rules.
- Experiment state is visible and auditable.
- Failed experiments do not silently mutate the live system.

### Testing
- Unit tests for lifecycle transitions.
- Integration tests from debate item -> experiment creation.
- Rollback tests.

---

## Task 5.3 — Bridge experiments into rule/playbook lifecycle

### Context
The system needs a disciplined promotion path from idea -> test -> live behavior.

### Prerequisites
- Task 5.2 complete.
- Rule and playbook registries available.

### Detailed development instructions
Define promotion paths:
- debate item -> hypothesis rule,
- hypothesis rule -> experiment,
- successful experiment -> probation playbook/rule version,
- probation -> confirmed,
- confirmed -> optional hardcoded promotion.

Hardcoded rules must remain rare and manually approved.

### Validation / acceptance criteria
- Every promoted rule/version can be traced to a debate item or explicit operator action.
- Promotion requires evidence, not streak-based intuition.

### Testing
- End-to-end lifecycle tests.
- Traceability tests from live rule back to source observation.

---

# PHASE 6 — DASHBOARD, API, AND ANALYTICS EXPANSION

## Goal
Expose the new engine layers so the system is understandable, governable, and reviewable.

---

## Task 6.1 — Expand API routes for market state, playbooks, risk budgets, and experiments

### Context
The dashboard cannot remain plan/positions-centric if the system is becoming a real operating system.

### Prerequisites
- Prior phases have API-servable data.
- Existing FastAPI auth model remains in place.

### Detailed development instructions
Add routes such as:
- `GET /api/market-state/current`
- `GET /api/market-state/history`
- `GET /api/playbooks`
- `GET /api/playbooks/{id}`
- `GET /api/playbooks/eligibility/today`
- `GET /api/risk/budget/today`
- `GET /api/risk/allocations/today`
- `GET /api/execution-quality/today`
- `GET /api/anomalies/today`
- `GET /api/experiments`
- `POST /api/experiments/{id}/pause`
- `POST /api/experiments/{id}/resume`
- `GET /api/progress/readiness`

Ensure operator actions are logged immutably.

### Validation / acceptance criteria
- API exposes current state and historical state clearly.
- All new write actions generate operator audit rows.
- API pagination is supported where record counts can grow.

### Testing
- Route auth tests.
- Pagination tests.
- Operator action logging tests.

---

## Task 6.2 — Add new dashboard screens and upgrade existing flows

### Context
The operator needs to see why the system is acting, not just what orders it placed.

### Prerequisites
- Task 6.1 complete.
- Existing dashboard screens stable.

### Detailed development instructions
Add or upgrade screens/components:

#### Market State screen
- current regime,
- confidence,
- feature snapshot,
- recent regime timeline,
- trade mode.

#### Playbook screen
- active playbooks,
- suppressed playbooks,
- reason codes,
- stats by regime,
- version history.

#### Risk screen
- session budget total/remaining,
- current allocations,
- blocked candidates,
- no-trade success counters.

#### Execution Quality screen
- slippage chart,
- quote age,
- fill latency,
- spread stability,
- quality grade by playbook.

#### Experiments screen
- active experiments,
- evidence summaries,
- pause/resume controls,
- promotion readiness.

Upgrade BotProgress so it shows competence/readiness scores rather than mostly session count.

### Validation / acceptance criteria
- Operator can explain a trade using dashboard data alone.
- Operator can explain a no-trade day using dashboard data alone.
- New screens perform well with pagination and caching.

### Testing
- UI rendering tests.
- WebSocket event update tests.
- Manual workflow tests for market-state to eligibility to execution-quality trace.

---

## Task 6.3 — Add analytics exports and daily reports

### Context
You will need offline analysis and agent-assisted reviews later.

### Prerequisites
- Structured review, experiments, and execution-quality data available.

### Detailed development instructions
Add export jobs for:
- daily session package,
- playbook performance package,
- execution-quality package,
- experiment progress package,
- phase readiness package.

Use versioned export schemas in `/data/exports`.

### Validation / acceptance criteria
- Each day/session can be exported as a consistent bundle.
- Exports are stable enough for notebooks, agents, or later warehouse ingestion.

### Testing
- Export contract tests.
- Backward compatibility tests on schema versioning.

---

# PHASE 7 — COMPETENCE GATES AND CONTROLLED ROLLOUT

## Goal
Make autonomy earned by evidence, not just session count.

---

## Task 7.1 — Replace simple phase progression with readiness scoring

### Context
The old Student -> Apprentice progression by session count is useful as a placeholder, but not enough for true promotion.

### Prerequisites
- Prior phases complete enough to generate readiness metrics.
- Existing phase override logging already works.

### Detailed development instructions
Create a readiness scorer using:
- plan accuracy,
- playbook discipline,
- execution reliability,
- slippage stability,
- risk discipline,
- no-trade discipline,
- anomaly rate,
- reconciliation quality.

Keep the old session-count rule as a floor if you want, but require minimum readiness thresholds too.

Example promotion logic:
- Student -> Apprentice requires minimum sessions **and** readiness threshold.
- Apprentice -> Autonomous requires explicit operator approval **and** higher readiness threshold.
- Readiness deterioration can auto-demote to reduced mode, but not silently reassign human-approved phase without logging.

### Validation / acceptance criteria
- Phase recommendation is evidence-based.
- Operator can see why a phase promotion is blocked.
- Readiness scores are historically stored.

### Testing
- Unit tests for scoring.
- Backfill tests on old session history.
- Edge-case tests for strong P&L but poor discipline.

---

## Task 7.2 — Controlled paper rollout and canary framework

### Context
The right way to validate this system is not all-at-once autonomy.

### Prerequisites
- Readiness scoring exists.
- Dashboard and exports can explain behavior.

### Detailed development instructions
Define rollout modes:
- `observe_only`
- `paper_shadow`
- `paper_active`
- `micro_live`
- `limited_live`

Create per-mode restrictions:
- maximum daily trades,
- maximum daily budget,
- eligible playbooks,
- allowed instruments,
- operator intervention requirements.

Use the current operator_actions framework for mode changes.

### Validation / acceptance criteria
- Each rollout mode has explicit system constraints.
- Moving to a higher mode requires evidence and logged operator action.
- Canary failures can automatically revert mode.

### Testing
- Mode transition tests.
- Kill-switch tests.
- Auto-revert tests on anomaly/quality failures.

---

## Task 7.3 — Final acceptance harness for “operating system” quality

### Context
Before calling this a true long-term autonomous engine path, you need one consolidated acceptance harness.

### Prerequisites
- All prior phases at least minimally implemented.

### Detailed development instructions
Create a final acceptance matrix that proves the system can:
- classify state,
- allow/suppress playbooks correctly,
- allocate risk appropriately,
- reject poor execution environments,
- explain no-trade days,
- preserve full auditability,
- promote ideas only through governed evidence,
- keep AI outside the hot path.

Document this in `docs/acceptance_matrix_tradeos.md`.

### Validation / acceptance criteria
- The system passes the matrix on replay and paper trading.
- Failures are tied to concrete remediation items.
- There is a clear “not ready for live” state if governance metrics fail.

### Testing
- Full integration suite.
- Historical replay suite.
- Multi-day paper soak test.
- Disaster/fault injection pass.

---

# 5. Playbook examples to seed immediately

These should exist in the first registry seed set.

## 5.1 Trend continuation pullback
- **Use when:** market state is trending with orderly pullbacks.
- **Avoid when:** strong event risk or sudden range compression dominates.
- **Needed fields:** pullback depth, trend confirmation, invalidation swing, liquidity quality.
- **Expected behavior:** continuation entry, controlled stop, moderate hold time.

## 5.2 Opening drive continuation
- **Use when:** opening expansion has directional conviction and liquidity is healthy.
- **Avoid when:** first move is news-whipsaw or opening reversal conditions dominate.
- **Needed fields:** opening range metrics, volume confirmation, extension threshold.
- **Expected behavior:** early-session momentum expression with tighter execution controls.

## 5.3 Failed breakout reversal
- **Use when:** a clear breakout attempt loses acceptance and re-enters prior structure.
- **Avoid when:** breakout is still structurally healthy or event volatility is unresolved.
- **Needed fields:** breakout level, failure confirmation, reclaim/reject logic, invalidation above/below failed break.
- **Expected behavior:** reversal entry with explicit confirmation requirement.

## 5.4 Range rejection scalp
- **Use when:** state is range and boundaries are being respected.
- **Avoid when:** trend expansion is building or spreads are unstable.
- **Needed fields:** range boundary, rejection signature, mean-reversion target.
- **Expected behavior:** smaller targets, tighter time stops, strong skip discipline.

## 5.5 Event-day only fade
- **Use when:** post-event overextension appears after the high-volatility burst has settled.
- **Avoid when:** event impulse is still expanding or execution quality is poor.
- **Needed fields:** event window rules, cooldown window, overextension threshold, fade invalidation.
- **Expected behavior:** reduced size, high caution, strong execution-quality gating.

## 5.6 Event-day no-trade
- **Use when:** event conditions, data quality, or execution instability make participation lower quality than waiting.
- **Avoid when:** never; this is the explicit defensive playbook.
- **Needed fields:** hard event blocks, spread/latency limits, operator override rules.
- **Expected behavior:** preserve capital and record a successful no-trade day when appropriate.

---

# 6. Recommended repository additions

```text
engine/
  market_state/
    __init__.py
    features.py
    classifier.py
    contracts.py
    snapshot_writer.py
  playbooks/
    __init__.py
    registry.py
    resolver.py
    mapper.py
  experiments/
    __init__.py
    manager.py
    evaluator.py
  health/
    __init__.py
    governor.py
  analytics/
    readiness.py
    exports.py
```

Add docs:

```text
docs/
  market_state_taxonomy.md
  playbook_registry.md
  risk_budgeting.md
  execution_quality_governor.md
  experiments_lifecycle.md
  rollout_modes.md
  acceptance_matrix_tradeos.md
```

---

# 7. Non-negotiable constraints

- No AI in live execution hot path.
- Hard risk rules remain absolute.
- Every trade and every skip must be explainable.
- Market state must gate playbooks before trigger logic.
- Execution quality may block a valid trade.
- No rule/playbook promotion without governed evidence.
- “Do nothing” must count as a valid successful outcome.
- Promotion to higher autonomy requires competence, not just elapsed sessions.

---

# 8. What success looks like

TradeOS v1 is successful when:

- it classifies the session before hunting trades,
- it can clearly say why a playbook is eligible or suppressed,
- it sizes by bounded risk budget instead of raw conviction,
- it refuses trades when execution conditions are poor,
- it learns through experiments rather than impulse edits,
- it can explain profitable days, losing days, and flat days with equal clarity.

That is the path from a rule-following clone toward a real autonomous trading engine.
