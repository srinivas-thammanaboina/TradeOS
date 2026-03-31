# SELF.CLONE Evolution Blueprint v1

## Purpose

This document translates the current **SELF.CLONE v4** system into a clearer path toward a more durable, long-term autonomous trading engine.

The main conclusion is:

> Do not throw away SELF.CLONE.
> Keep the existing executor shell and discipline controls.
> Build the missing "brain" above it.

In its current form, SELF.CLONE is already much closer to a real trading operating system than the guru-alert bot or the polymarket arbitrage bot. Its main weakness is not lack of safety or lack of structure. Its weakness is that it is still primarily a **plan-driven executor with learning around the edges**, rather than a **market-state-driven autonomous engine**.

---

## What to Keep Exactly As-Is

These parts of SELF.CLONE are strong and should remain intact:

- **AI boundary**
  - No AI in the hot path.
  - AI does not override deterministic risk or execution safeguards.

- **Hardcoded risk supremacy**
  - Risk checks remain above any adaptive or AI-assisted logic.

- **Decision log before order**
  - Every order should continue to require explicit reasoning and auditability.

- **Duplicate prevention / idempotency**
  - Protect against repeated submissions, retries, and accidental duplicates.

- **Force-close / intraday-only v1 controls**
  - Continue to protect the account from overnight drift and orphaned positions.

- **Debate items must become hypotheses first**
  - New ideas should never become live rules immediately.

- **Immutable audit trail**
  - Every action, decision, override, and result must remain traceable.

These are not minor engineering choices. These are the parts that already make SELF.CLONE behave more like a disciplined trading firm than a hobby bot.

---

## Core Diagnosis

SELF.CLONE already behaves like a **discipline and execution shell**.

What it still lacks is a stronger layer above the rule engine that can answer:

- What kind of market day is this?
- Which playbooks are even allowed today?
- How much risk should be allocated right now?
- Is the environment healthy enough to trade?
- Is a no-trade decision the correct outcome?

Without that higher layer, the system risks becoming a very well-engineered **static rules machine** rather than an evolving autonomous trading engine.

---

# Recommended Enhancements

## 1) Add a Real Market State Engine

### Why it matters

Right now, regime exists in the plan schema and rule structure, but it still behaves more like supporting metadata than the actual brain of the system.

A disciplined autonomous trader does not start with:

- "Did price hit my level?"

A disciplined autonomous trader starts with:

- "What kind of market environment is this?"

### What to build

Create a dedicated **Market State Engine** that runs on a fixed interval, such as every 5–15 minutes.

It should classify conditions like:

- trend
- range
- high volatility
- low volatility
- event-driven day
- compressed/opening balance day
- breakout/follow-through day
- unstable execution day

### Required outputs

The engine should output a structured snapshot such as:

- `regime`: trend / range / event / low_vol / high_vol
- `volatility_condition`
- `breadth_condition`
- `opening_structure`
- `liquidity_quality`
- `execution_quality_state`
- `conviction_score`
- `trade_mode`: allowed / reduced / blocked

### Resulting behavior

Instead of:

- trader writes setups
- engine waits for triggers

Move toward:

- engine classifies market state
- market state enables or disables playbooks
- only then can setups be considered

### Acceptance criteria

- The system can produce a market-state snapshot without requiring trader intervention.
- Market-state outputs are stored in the database for later review.
- Every trade and every skipped trade can be linked back to a market-state snapshot.
- Certain playbooks can be automatically blocked based on regime.

---

## 2) Turn Setups into a Playbook Registry

### Why it matters

Your current setup structure supports good session-level planning, but it still risks becoming a giant pile of custom rules.

You do not want:

- 500 fragile conditions

You want:

- 10–20 durable playbooks
- each tested by regime, time window, and execution quality

### What to build

Create a formal **Playbook Registry**.

Each playbook should be a reusable object with its own metadata, statistics, and gating rules.

### Each playbook should include

- `playbook_id`
- `name`
- `description`
- `valid_regimes`
- `invalid_regimes`
- `ideal_time_windows`
- `required_market_conditions`
- `invalidation_conditions`
- `entry_pattern`
- `exit_logic`
- `expected_hold_time`
- `expected_MAE`
- `expected_MFE`
- `expected_slippage`
- `instrument_preferences`
- `minimum_sample_size`
- `enabled_status`

### Example playbooks

#### Trend continuation pullback
- Use only in confirmed trend regime.
- Requires directional trend confirmation, healthy breadth, and stable liquidity.
- Entry occurs on pullback into a predefined support zone or structural retracement.
- Avoid when volatility is chaotic or when execution quality is poor.

#### Opening drive continuation
- Valid only during the opening window.
- Requires strong opening imbalance and follow-through confirmation.
- Designed for days where price establishes directional intent early.
- Disable when opening range is noisy, overlapping, or spread quality is poor.

#### Failed breakout reversal
- Valid when breakout attempts repeatedly fail and price re-enters prior range.
- Requires rejection evidence and controlled risk.
- Particularly useful in non-trending or trap-prone environments.

#### Range rejection scalp
- Valid only in range regime.
- Uses edge-of-range rejection as the setup trigger.
- Should be disabled immediately if range conditions break into trend.

#### Event-day only fade / no-trade
- Special playbook for CPI, FOMC, Powell, major earnings, or headline-driven sessions.
- In many cases, the correct output is not a trade but a hard **no-trade** or **reduced-risk** state.
- This playbook should primarily govern whether the system participates at all.

### Acceptance criteria

- Every trade must map to an approved playbook.
- Every playbook has regime restrictions and tracked expectancy.
- The system can disable a playbook automatically when its environment is invalid.
- Playbook statistics are tracked separately from raw trade logs.

---

## 3) Replace Simple Sizing with a Risk Budget Engine

### Why it matters

Current dynamic sizing is a good safety mechanism, but it is still too primitive for a more autonomous trading engine.

A better system does not just ask:

- "How much am I down today?"

It should also ask:

- "How good is this regime?"
- "How reliable is this playbook here?"
- "Is execution quality normal?"
- "Is this idea correlated with other open exposures?"

### What to build

Create a **Risk Budget Engine** that decides both eligibility and size.

### Inputs

- regime quality
- playbook expectancy
- time-of-day risk
- recent slippage
- quote stability
- event risk
- drawdown state
- exposure concentration
- open correlation risk
- bot-health state

### Outputs

- `trade_allowed`
- `risk_mode`: normal / reduced / blocked
- `max_size_for_trade`
- `max_daily_risk_remaining`
- `playbook_risk_multiplier`
- `instrument_risk_multiplier`

### Acceptance criteria

- Two trades with the same setup can receive different sizes if environment quality differs.
- Bad execution conditions can reduce size automatically.
- The system can block new risk even when a setup technically appears valid.
- Risk budget decisions are logged and reviewable.

---

## 4) Upgrade Retrospection into a Full Experiment Engine

### Why it matters

Retrospection and debate are strong features, but they can still remain too qualitative if not converted into explicit experiments.

Without formal experiments, the system can easily "learn" false lessons from short streaks or recent emotional outcomes.

### What to build

Create an **Experiment Engine** that formalizes all proposed improvements.

### Every experiment should include

- `experiment_id`
- `hypothesis`
- `linked_playbook`
- `target_metric`
- `baseline_period`
- `test_period`
- `required_sample_size`
- `stop_criteria`
- `success_criteria`
- `rollback_rule`
- `status`: planned / running / passed / failed / rolled_back

### Experiment outcome types

Every debated improvement should become one of:

- discard
- observe only
- controlled experiment

### Acceptance criteria

- Rule changes cannot go directly from debate into production.
- Every promoted improvement has supporting experiment history.
- Failed experiments are rolled back cleanly.
- Experiment results are visible per playbook and per regime.

---

## 5) Add a Real Execution Quality Layer

### Why it matters

Current routing and contract selection protect correctness, but they do not yet build execution edge.

For short-horizon options and intraday systems, execution quality is part of the strategy.

### What to build

A dedicated **Execution Quality Layer** should capture and score:

- quote stability before entry
- spread width at decision time
- slippage vs midpoint
- slippage vs decision timestamp
- fill latency
- adverse excursion after fill
- cancel/replace frequency
- order acknowledgement latency
- stale quote detection

### Use these metrics to govern behavior

- If spread is unstable, reduce size or skip.
- If quote age spikes, block trades.
- If a playbook’s recent slippage exceeds tolerance, disable that playbook temporarily.
- If a broker/API session behaves abnormally, halt new entries.

### Acceptance criteria

- Execution quality is tracked independently of PnL.
- A profitable playbook can still be disabled if execution degrades.
- The system can auto-reduce risk when latency or slippage worsens.
- Execution metrics are visible on dashboards and in review logs.

---

## 6) Add a Bot Health / Anomaly Governor

### Why it matters

A real autonomous engine must know when **it** is unhealthy, not just when the market is difficult.

### What to build

Create a **Bot Health Governor** that monitors:

- data lag
- quote staleness
- stream disconnect rate
- broker/API reject spikes
- DB write latency
- reconciliation mismatches
- abnormal fill/slippage behavior
- restart/recovery anomalies
- too many manual overrides in one session
- schema/config mismatch

### Outputs

- health score
- subsystem status by component
- escalation state
- halt recommendation
- auto-demotion trigger

### Acceptance criteria

- The bot can block itself from trading when health is degraded.
- Health events are visible in logs and dashboards.
- Auto-demotion from more autonomous modes is possible.
- Bot health can be reviewed separately from strategy performance.

---

## 7) Make Phase Progression Competence-Based, Not Time-Based

### Why it matters

Phase progression based mainly on session counts is too weak.

Autonomy should be earned by evidence, not by elapsed time.

### What to build

Replace simple progression logic with a **Phase Readiness Score**.

### Inputs for readiness scoring

- execution reliability
- slippage stability
- plan adherence quality
- low error rate
- reconciliation accuracy
- sample size per playbook
- stability across regimes
- acceptable drawdown behavior
- low override frequency
- no unresolved anomalies

### Example phase gates

#### Student -> Apprentice
- minimum sessions completed
- execution reliability above threshold
- no severe reconciliation failures
- stable slippage
- playbook tagging accuracy above threshold

#### Apprentice -> Assisted Autonomy
- minimum validated playbook sample sizes
- positive expectancy after costs in approved regimes
- healthy bot score over rolling window
- successful experiment history

#### Assisted Autonomy -> Higher Autonomy
- proven no-trade discipline
- multiple months of operational stability
- low anomaly frequency
- no repeated policy breaches

### Acceptance criteria

- Phases cannot advance only because time passed.
- Phase progression is measurable and auditable.
- The system can be automatically demoted if readiness falls.

---

## 8) Add a No-Trade Success Model

### Why it matters

Most plan-driven bots are secretly optimized to find trades.

A disciplined autonomous system must recognize that these are all valid positive outcomes:

- correctly traded
- correctly skipped
- correctly stayed flat all day

### What to build

Track no-trade and skip quality explicitly.

### Example skip reasons

- regime invalid
- spread/liq quality too poor
- event risk too high
- playbook edge absent
- bot health degraded
- signal present but risk budget denied

### Acceptance criteria

- Skipped trades are first-class review objects.
- Daily review can mark "correct no-trade session" as success.
- No-trade discipline contributes positively to phase readiness.

---

## 9) Separate Signal Layer from Trade Expression Layer

### Why it matters

Long term, your trading brain should not depend entirely on a single expression vehicle such as short-dated options.

The core signal should decide:

- there is an edge
- there is no edge
- risk is high
- expression should be conservative

Then a separate layer decides whether the best expression is:

- options
- futures
- shares/ETF
- no trade

### What to build

Refactor architecture into:

1. market-state engine
2. playbook decision layer
3. risk budget engine
4. expression selector
5. execution engine

### Acceptance criteria

- A playbook can support multiple expression types.
- The core signal logic remains unchanged if the execution instrument changes.
- The system can decline to express a valid signal if no suitable instrument exists.

---

## 10) Expand the Data Model

### Why it matters

Your current schema is already good, but the next stage needs additional entities to measure the system correctly.

### Recommended new tables

- `playbooks`
- `playbook_stats_daily`
- `market_state_snapshots`
- `risk_budget_decisions`
- `execution_quality`
- `anomaly_events`
- `experiments`
- `experiment_observations`
- `phase_readiness_scores`
- `skip_decisions`

### Acceptance criteria

- Every trade, skip, and anomaly can be linked to regime, playbook, and system state.
- Data is sufficient for dashboards, reviews, and controlled experiments.

---

# Recommended Build Order

## Phase A — Must Add First

1. **Market State Engine**
2. **Playbook Registry**
3. **Competence-based phase gates**
4. **Execution Quality Layer**

These four upgrades create the missing brain above the current executor shell.

## Phase B — Add Next

5. **Risk Budget Engine**
6. **Experiment Engine**
7. **Bot Health Governor**

These upgrades improve durability and reduce the chance of false learning or operational blowups.

## Phase C — Later Expansion

8. **No-Trade Success Model**
9. **Signal vs Expression separation**
10. **Multi-instrument / deeper autonomy**

These are important, but should come after the core decision and governance layers are stable.

---

# Clean Summary

SELF.CLONE does **not** need more random rules.

It needs to evolve from:

- **daily plan executor with memory**

into:

- **market-state + playbook + risk-budget + execution-governor engine**

The correct path is:

- keep the current safety and audit shell
- stop adding more conditionals inside the executor
- build the missing decision layers above it
- measure experiments formally
- reward correct no-trade behavior
- earn autonomy through competence, not time

---

# Final One-Line Direction

> Keep the current executor shell; build a brain above it, not more conditionals inside it.
