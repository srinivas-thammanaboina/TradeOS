# TradeOS Futures — v1 Product Scope

> This document locks the v1 scope. Everything not listed here is explicitly out of scope.

---

## Supported Instruments

| Instrument | Root | Exchange | Status |
|---|---|---|---|
| Micro E-mini S&P 500 | MES | CME | **v1 — live eligible** |
| Micro E-mini Nasdaq-100 | MNQ | CME | **v1 — live eligible** |
| E-mini S&P 500 | ES | CME | v1.1+ — competence gated |
| E-mini Nasdaq-100 | NQ | CME | v1.1+ — competence gated |

v1 live trading is **micros only** (MES, MNQ). ES/NQ specs exist in the instrument registry for analytics and readiness scoring but are blocked for new entries in Student and Apprentice phases.

---

## Supported Session Style

### v1 default: RTH only
- Primary trading window: **9:30 AM – 4:00 PM ET** (Regular Trading Hours)
- Pre-open observation: **9:00 AM – 9:30 AM ET**
- Globex overnight data is ingested for context (overnight range, gap, inventory) but no overnight trading in v1.

### Session windows (from session_windows.yaml)

| Window | Time (ET) | v1 Mode |
|---|---|---|
| Globex overnight | 6:00 PM – 9:00 AM | Observation only |
| Pre-open | 9:00 AM – 9:30 AM | Observation only |
| Opening drive | 9:30 AM – 10:15 AM | Opening-drive playbooks only |
| Mid-morning | 10:15 AM – 11:30 AM | Full / state-dependent |
| Lunch | 11:30 AM – 1:00 PM | Reduced by default |
| Afternoon | 1:00 PM – 3:30 PM | Full / state-dependent |
| Settlement / close | 3:30 PM – 4:00 PM | Flatten policy active |
| Post-close | 4:00 PM – 6:00 PM | No new entries |

---

## Flat-by-EOD Policy

**v1: All positions must be flat by 4:00 PM ET** (RTH close).

- `FLAT_BY_EOD=true` is the default and enforced in v1.
- The settlement/close window (3:30–4:00 PM) restricts new entries and warns on open positions.
- At 4:00 PM, any remaining positions are force-flattened.
- Overnight holds are a future capability (v2+) gated behind competence and operational stability evidence.

---

## Broker

**v1: Interactive Brokers (IBKR)**

- Primary connectivity: IB Gateway / socket API
- Paper trading for all phases until live readiness is proven
- Deployment: containerized or droplet-hosted (same model as current SELF.CLONE deployment)
- All execution flows through `BrokerAdapter` interface — IBKR is the first concrete implementation
- See `docs/futures_broker_policy_v1.md` for full broker policy

---

## Event Blackout Policy

**Mandatory for Tier-1 events in v1.**

### Tier-1 events (mandatory blackout)
- CPI
- NFP (Non-Farm Payrolls)
- FOMC Rate Decision

### Tier-2 events (configurable blackout)
- FOMC Minutes
- Fed Chair speeches
- PPI
- Retail Sales

### Blackout behavior
- Pre-event: no new entries for 30 minutes before Tier-1 events
- During event: `event_day_no_trade` playbook overrides all others
- Post-event: 15-minute cooldown requiring normalized spreads before re-entry
- Positions: force-flatten before Tier-1 events (configurable per event)
- Dynamic activation: blackout also activates mid-session if execution quality or bot health degrades sharply

---

## Trading Mode

**v1 starts in paper-only mode.**

Rollout ladder:
1. Historical replay only
2. Paper trading with live data (v1 default start)
3. Micro live — 1 contract max
4. Micro live — bounded scaling
5. Mini enablement (v1.1+)

Progression requires evidence-based competence gates, not elapsed time.

---

## v1 Playbooks

Six seed playbooks:
1. `trend_continuation_pullback`
2. `opening_drive_continuation`
3. `failed_breakout_reversal`
4. `range_rejection_scalp`
5. `event_day_only_fade`
6. `event_day_no_trade`

---

## Explicitly Out of Scope for v1

- Options trading
- Spread / multi-leg strategies
- Cross-broker smart routing
- Overnight swing holds
- Discretionary manual trade drafting during live session
- M2K / RTY / other non-ES-family products
- Multiple simultaneous broker connections
- AI-driven trade execution (AI restricted to post-session review only)
- Autonomous rule promotion without operator approval
- Direct production deployment without paper validation

---

## Phase Model

| Phase | Instruments | Max Qty | Autonomy |
|---|---|---|---|
| Student | MES, MNQ | 2 per instrument | Plan approval required, no auto-debate |
| Apprentice | MES, MNQ | 5 per instrument | Auto-debate, experiments allowed |
| Autonomous | MES, MNQ, ES*, NQ* | Phase-gated | Full autonomy within hard caps |

*ES/NQ require separate competence gates.

---

## Success Criteria for v1

v1 is successful when:
- The system classifies session state before evaluating trades
- Playbooks are eligible or suppressed with explicit reason codes
- Risk is sized from tick economics, not arbitrary position sizes
- Poor execution conditions block or reduce trades
- No-trade days are tracked as valid outcomes
- Every decision is auditable: trade, skip, halt, and flatten
- Paper trading demonstrates operational stability over 30+ sessions
