# TradeOS Code Review — Round 3

Repo reviewed: `srinivas-thammanaboina/TradeOS` (current `main`)

## Overall

Good progress. The project structure is cleaner, the repo now has a clearer futures-first identity, and the broker / market-state / risk / API modules are much easier to review than in the earlier rounds. The main remaining issues are not cosmetic — they are around **execution safety**, **callback correctness**, **startup coupling**, and **missing test coverage**.

My biggest concern is that several paths look production-shaped, but a few of the most important safety behaviors are still either stubbed or only partially wired:

- stale-ack handling stops at status return and does not reconcile/escalate
- reconnect logic can duplicate IB event handlers
- trade subscription can overwrite the quote callback
- scheduler still contains TODOs in critical market-close / execution-start paths
- test directories are present but effectively empty

---

## What looks better

### 1. Repo structure is much stronger
The separation between `broker`, `market_state`, `playbooks`, `risk`, `health`, `storage`, and `api` is good. This is now much closer to a maintainable trading system than a monolithic script.

### 2. Config is explicit and readable
`engine/config.py` is easy to follow and the settings object is much more reviewable than scattered env access.

### 3. IBKR adapter is becoming usable
The adapter already covers connect / disconnect / qualify / submit / bracket / cancel / modify / normalize, which is a solid base.

### 4. Market-data adapter has a useful watchdog
The watchdog and cached quote/trade state are good additions for observability.

### 5. Health endpoint is more honest
`/health` now actually probes DB / Redis / broker instead of returning a fake green status.

---

## Findings

## 1) `subscribe_trades()` can overwrite the quote callback
**Severity: High**

### Where
- `engine/broker/ibkr_data.py:48-50`
- `engine/broker/ibkr_data.py:80-87`

### Problem
`subscribe_quotes()` stores the callback in `self._quote_callback`.

```python
self._quote_callback = callback
```

Then `subscribe_trades()` does this:

```python
self._trade_callback = callback
...
if symbol not in self._quote_subscriptions:
    await self.subscribe_quotes([symbol], callback)
```

If the symbol is not already subscribed, this passes the **trade callback** into `subscribe_quotes()`, which overwrites the existing quote callback.

That means a component expecting quote-shaped payloads can silently start receiving trade-shaped payload behavior or vice versa.

### Why it matters
This is a real runtime correctness bug. If market-state logic and execution-quality logic rely on quote updates while another consumer subscribes for trades later, one can break the other.

### Recommendation
Separate subscription setup from callback registration.

Suggested shape:
- `subscribe_quotes(symbols, quote_callback=None)`
- `subscribe_trades(symbols, trade_callback=None)`
- internal `_ensure_symbol_subscribed(symbol)` that never mutates callbacks

---

## 2) IB reconnect path can register duplicate event handlers
**Severity: High**

### Where
- `engine/broker/ibkr_adapter.py:90-105`
- `engine/broker/ibkr_adapter.py:490-514`

### Problem
Every time `connect()` succeeds, the adapter appends handlers again:

```python
self.ib.execDetailsEvent += self._handle_exec_details
self.ib.orderStatusEvent += self._handle_order_status
self.ib.errorEvent += self._handle_error
self.ib.disconnectedEvent += self._handle_disconnect
```

But reconnects call `connect()` again from `_reconnect_loop()`, and there is no guard preventing duplicate registration.

### Why it matters
After one or more disconnect/reconnect cycles, you can start seeing:
- duplicate fill callbacks
- duplicate order-status callbacks
- repeated anomaly logging
- confusing reconciliation behavior

For a trading engine, duplicated fill/status callbacks are dangerous.

### Recommendation
Add a handler-registration guard exactly like you already did in `IBKRMarketDataAdapter`.

Example:
- `self._handlers_attached = False`
- only attach once
- optionally detach explicitly on disconnect if needed

---

## 3) `BROKER_RECONCILE_TIMEOUT_MS` exists in config but is not actually used
**Severity: High**

### Where
- `engine/config.py:170-171`
- `engine/broker/ibkr_adapter.py:52-76`
- `engine/broker/ibkr_adapter.py:422-446`
- `engine/main.py:151-157`

### Problem
You carry `BROKER_RECONCILE_TIMEOUT_MS` all the way from config into the adapter constructor, but `_wait_for_ack()` only returns `"stale_ack"` after `ack_timeout_ms` and stops there.

There is no second-stage reconciliation timer that:
- re-queries broker order state
- escalates to `unknown_needs_reconcile`
- persists anomaly / operator action requirement
- blocks duplicate retry submission until reconciled

### Why it matters
This is one of the highest-risk behaviors in the entire system. In live futures trading, stale acknowledgements are precisely where accidental duplicate orders and broken recovery paths happen.

### Recommendation
Implement the full two-stage flow:
1. `ack_timeout_ms` → mark `stale_ack`
2. schedule reconciliation until `reconcile_timeout_ms`
3. final state becomes one of:
   - `acknowledged`
   - `filled`
   - `cancelled`
   - `rejected`
   - `unknown_needs_reconcile`
4. persist anomaly + suppress retries until reconciled

Right now the config suggests this exists, but the code does not.

---

## 4) Bracket children do not carry `orderRef` lineage
**Severity: Medium-High**

### Where
- `engine/broker/ibkr_adapter.py:285-321`

### Problem
Only the parent order gets an `orderRef`:

```python
parent_order.orderRef = client_order_id
```

The target and stop child orders are placed without their own consistent lineage marker.

### Why it matters
You can still infer linkage from IB parent/child IDs, but for your own audit trail, reconciliation, exports, anomaly review, and incident debugging, you want every order in the bracket to carry stable lineage.

### Recommendation
Set child refs explicitly, for example:
- parent: `client_order_id`
- target: `f"{client_order_id}:tp"`
- stop: `f"{client_order_id}:sl"`

Also remove `reverse_action` if you are not using it.

---

## 5) Scheduler still has hardcoded behavior and incomplete critical jobs
**Severity: High**

### Where
- `engine/scheduler.py:46-110`
- `engine/scheduler.py:85-89`
- `engine/scheduler.py:235-258`
- `engine/scheduler.py:272-284`

### Problems
#### A. Precondition checks are not actually fully config-derived
The file says times are “derived from config, not hardcoded”, but this job is still pinned to minute `0`:

```python
CronTrigger(hour=rth_h, minute=0, timezone=self.tz)
```

So if `RTH_START` changes away from `09:30`, the “30 minutes before open” assumption breaks.

#### B. Execution engine start is still TODO
```python
# TODO: Start execution engine (Phase 5)
```

#### C. End-of-day flatten is still TODO
```python
# TODO: Flatten all positions via execution engine
```

### Why it matters
These are not small omissions. The scheduler owns market-open and market-close safety. If “build is completed,” these should not still be TODOs in the live path.

### Recommendation
- derive precondition timing from a configurable offset, not `minute=0`
- implement the execution-engine start hook or explicitly gate the repo as “not execution-complete yet”
- implement forced flatten via broker adapter / execution service before treating the project as live-safe

---

## 6) Phase progression still auto-promotes by session count
**Severity: Medium**

### Where
- `engine/scheduler.py:314-338`
- README says: “Autonomy is earned by competence, not elapsed time”

### Problem
Current logic still does:

```python
if count >= 30:
    return BotPhase.APPRENTICE
```

### Why it matters
This is an architectural drift issue. The repo documentation now correctly frames autonomy as competence-gated, but the actual phase resolver still promotes based on elapsed closed sessions.

### Recommendation
Replace the simple `count >= 30` gate with a readiness/competence score based on objective metrics, even if the first version is simple:
- execution reliability
- plan accuracy
- slippage stability
- reconciliation cleanliness
- anomaly rate

Until that exists, at least rename this behavior honestly in comments/docs so the code and docs do not contradict each other.

---

## 7) Anthropic API key is required even though AI is described as post-session only
**Severity: Medium**

### Where
- `engine/config.py:175`
- README: AI described as post-session only / not in live path

### Problem
Startup hard-requires:

```python
ANTHROPIC_API_KEY=_require("ANTHROPIC_API_KEY")
```

But the project explicitly describes AI as post-session only and not part of the live execution hot path.

### Why it matters
This unnecessarily couples live-engine startup to a non-critical dependency. You should be able to run market-state, broker, risk, scheduler, and API without an Anthropic key if AI features are disabled or not yet used.

### Recommendation
Make Anthropic optional unless:
- retrospection / debate / experiment generation is explicitly enabled, or
- the relevant service is starting in the current phase.

Suggested pattern:
- `ANTHROPIC_API_KEY` optional in config
- fail only when an AI-backed code path is invoked without a key

---

## 8) Quick start implies a full stack, but `docker-compose.yml` does not include IB Gateway
**Severity: Medium**

### Where
- `README.md:34-44`
- `docker-compose.yml:3-68`

### Problem
README says:

```bash
cp .env.example .env
# Edit .env with your IBKR and Anthropic credentials
docker compose up -d
```

But the compose file only starts:
- engine
- dashboard
- db
- redis

There is no `ib-gateway` or equivalent broker sidecar.

### Why it matters
A new reviewer/user reading the README will assume the system can come up broker-ready from one compose command. It cannot.

### Recommendation
Either:
- add an IB Gateway service / override file, or
- explicitly document that broker connectivity depends on an external Gateway/TWS instance and the compose stack is “app-only.”

Right now the quick start is more optimistic than the actual deployment topology.

---

## 9) Test structure exists, but there are effectively no real tests yet
**Severity: High**

### Where
- `tests/` tree exists, but `unit/`, `integration/`, and `smoke/` appear effectively empty aside from package markers
- `requirements.txt` does not include `pytest` or equivalent test tooling

### Problem
The repo now has safety-critical logic in:
- scheduler timing
- stale-ack behavior
- playbook resolution
- risk checks
- health scoring
- DB migration runner
- auth / health API

But there is no meaningful test suite in the repo yet.

### Why it matters
For a trading system, this is no longer optional. A project at this stage needs at least:
- unit tests for budget / risk / health / resolver logic
- integration tests for startup + DB migrations + health endpoint
- adapter tests using fakes/mocks around IB event handling

### Recommendation
Minimum immediate test plan:
1. unit tests for `RiskManager.check_entry_allowed()`
2. unit tests for `RiskBudgetEngine.compute_trade_allocation()`
3. unit tests for `BotHealthGovernor.compute_health()`
4. unit tests for `PlaybookResolver.resolve()`
5. integration test for `/health`
6. integration test for scheduler job registration
7. mock-based tests for IB reconnect handler registration and stale-ack flow

Also add test dependencies and a CI command.

---

## 10) Minor cleanup / correctness items
**Severity: Low**

### A. Unused variable
- `engine/broker/ibkr_adapter.py:282`
- `reverse_action` is assigned but never used

### B. Startup/config path still does a lot in one function
- `engine/main.py`
- workable for now, but the boot process would benefit from smaller lifecycle functions (`init_storage`, `init_broker`, `init_market_state`, etc.)

### C. `RiskManager.check_entry_allowed()` accepts `session_id` but does not use it
- not harmful, but either use it for audit correlation or remove it from the interface for now

---

## Recommended priority order

### Must fix before calling this live-safe
1. Fix callback overwrite bug in `IBKRMarketDataAdapter`
2. Fix duplicate handler registration on reconnect
3. Implement real stale-ack reconciliation using `BROKER_RECONCILE_TIMEOUT_MS`
4. Implement end-of-day flatten for `FLAT_BY_EOD`
5. Add real tests for risk / health / resolver / broker paths

### Should fix next
6. Add child `orderRef` lineage to bracket orders
7. Make scheduler offsets truly config-derived
8. Decouple AI key from non-AI startup
9. Align README quick start with actual broker deployment topology
10. Replace session-count phase promotion with competence gating

---

## Bottom line

This repo is moving in the right direction. The architecture is now much closer to a real trading operating system.

But I would **not** call the build “done” yet from an execution-safety perspective.

The biggest remaining gap is that the code already *looks* production-shaped, while a few of the most dangerous behaviors are still either:
- partially implemented
- implicitly assumed
- or untested

If you fix the broker callback/reconnect/stale-ack issues and add even a modest test suite, the project will be in a much stronger place.
