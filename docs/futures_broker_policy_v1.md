# TradeOS Futures — Broker Policy v1

> v1 commits to IBKR as the first futures broker. The architecture remains adapter-based for future evaluation of other venues.

---

## v1 Broker: Interactive Brokers (IBKR)

### Why IBKR for v1
- The existing SELF.CLONE operational base already assumes IB Gateway / Docker / droplet-style deployment
- Broker order lifecycle semantics (idempotency, reconciliation, bracket behavior, restart recovery) are broker-specific — naming the broker eliminates guesswork during implementation
- IBKR paper trading provides realistic futures execution simulation
- IBKR supports bracket/OCO orders natively, matching the execution model

### Connectivity path
- **Runtime**: IB Gateway (headless) via socket API
- **Protocol**: IB API (TWS API) — Python wrapper via `ib_insync` or direct socket
- **Deployment**: Same containerized or droplet-hosted model as current project
- **Paper mode**: IB Gateway paper trading account for all development and early live phases

---

## BrokerAdapter Boundary

All execution flows through the `BrokerAdapter` abstract interface. The IBKR implementation is the first concrete adapter.

### What stays inside the adapter

| Concern | Adapter Responsibility |
|---|---|
| Contract lookup | Translate root symbol + expiry to IBKR contract object |
| Order submission | Translate order intent to IBKR order type, submit via API |
| Order cancel/modify | Cancel or modify via IBKR order ID |
| Order status events | Receive and normalize IBKR order status callbacks |
| Fill events | Receive and normalize fill notifications |
| Position snapshot | Query IBKR for current open positions |
| Reconciliation snapshot | Query IBKR for open orders + positions for comparison |
| Account data | Query account equity, margin, buying power |
| Market data subscription | Subscribe to quotes/trades via IBKR data feed |
| Historical bars | Fetch historical OHLCV data |
| Calendar/hours | Query trading hours, holidays |

### What stays outside the adapter

| Concern | Engine Responsibility |
|---|---|
| Risk checks | RiskManager — never delegated to broker |
| Sizing decisions | BudgetEngine — uses instrument registry, not broker |
| Playbook eligibility | PlaybookResolver — market state driven |
| Decision logging | Engine writes trade_decisions before calling adapter |
| Reconciliation logic | Engine compares local vs broker, adapter only provides data |
| Bracket management | BracketManager coordinates, adapter submits individual orders |

---

## IBKR-Specific Configuration

```
BROKER_ADAPTER=ibkr
BROKER_API_KEY=127.0.0.1          # IB Gateway host
BROKER_SECRET_KEY=4002             # IB Gateway port (4002=paper, 4001=live)
BROKER_BASE_URL=127.0.0.1:4002    # Full gateway address
BROKER_DATA_URL=127.0.0.1:4002    # Same for data (IBKR uses single connection)
BROKER_PAPER_MODE=true
BROKER_ACK_TIMEOUT_MS=5000        # stale_ack threshold
BROKER_RECONCILE_TIMEOUT_MS=15000  # escalation to unknown_needs_reconcile
```

---

## Order Lifecycle with IBKR

### Submission flow
1. Engine creates `trade_decisions` row
2. Engine calls `BrokerAdapter.submit_order()` with client_order_id
3. Adapter translates to IBKR order and submits
4. Adapter receives `openOrder` callback → status = `acknowledged`
5. Adapter receives `orderStatus` callback → status = `filled` / `partially_filled` / `cancelled`

### stale_ack handling
- If no `openOrder` callback within `BROKER_ACK_TIMEOUT_MS` (5s):
  - Mark order as `stale_ack`
  - Freeze duplicate resubmission for same intent
  - Query IBKR for current order status
  - If IBKR confirms order exists → rebind local state
  - If still unknown after `BROKER_RECONCILE_TIMEOUT_MS` (15s) → escalate to `unknown_needs_reconcile`, block new entries for that instrument

### Bracket/OCO
- IBKR supports native bracket orders (parent + 2 children)
- Adapter submits bracket as single unit where possible
- Partial fills → adapter updates child order quantities
- Scale-out → adapter cancels/replaces remaining stop quantity

---

## Reconnection Policy

- On IB Gateway disconnect: adapter attempts reconnect with exponential backoff
- On reconnect: adapter re-subscribes to market data and order updates
- Engine runs reconciliation on reconnect before allowing new entries
- If reconnect fails for > 60s during market hours: engine halts new entries, records anomaly

---

## Future Broker Evaluation

Later phases may evaluate additional futures-native venues, but:
- All new brokers must implement the same `BrokerAdapter` contract
- No broker-specific logic should leak into the engine
- Evaluation happens only after v1 IBKR implementation is proven stable
- Any broker switch requires a documented migration plan and parallel testing period
