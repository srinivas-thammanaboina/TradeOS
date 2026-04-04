# TradeOS — Claude Code Project Guide

## What is this project?

TradeOS is a **futures trading operating system** (formerly SELF.CLONE). It classifies market state, selects playbooks, allocates tick-based risk, executes via IBKR with bracket/OCO orders, and learns through governed experiments.

## Tech stack

- **Engine**: Python 3.12, FastAPI, asyncpg, asyncio
- **Dashboard**: React 18, TypeScript, Vite, Tailwind
- **Database**: PostgreSQL 15
- **Cache/Events**: Redis 7
- **Broker**: Interactive Brokers (IB Gateway) via `ib_insync`
- **AI**: Anthropic Claude (post-session only — never in the live execution path)

## Project structure

```
engine/                    # Python backend
  main.py                  # 11-step startup orchestrator
  config.py                # All settings from env vars
  scheduler.py             # RTH-based scheduled jobs
  domain/                  # Enums, models, Pydantic schemas, AI policy
  instruments/             # Futures instrument specs (tick economics)
  contracts/               # Contract lifecycle / rollover
  market_state/            # Feature extraction, classifier, service, morning data
  playbooks/               # Registry, resolver, seed YAML
  risk/                    # Risk manager, budget engine, skip tracker, halts, exposure
  execution/               # Engine loop, order router, bracket mgr, partials, reconciliation, triggers
  quality/                 # Execution quality service + governor
  health/                  # Bot health governor (penalty-based)
  broker/                  # Adapter interfaces + IBKR concrete adapters
  planning/                # Plan parser, validator, executable plan builder
  retrospection/           # EOD review, trade review, debate engine
  memory/                  # Pattern library, retrieval, session memory
  experiments/             # Experiment lifecycle service
  analytics/               # Readiness scoring, data exports
  api/                     # FastAPI routes (12 route files)
  rules/                   # YAML rule files (hard rules, autonomy, regimes, triggers, exits, session windows)
  storage/                 # asyncpg pool + 12 SQL migrations
dashboard/                 # React SPA (12 screens)
infra/                     # nginx, docker-compose overrides, deploy script
docs/                      # Scope, broker policy, replay strategy, hardening checklist
```

## Key design rules

1. **No AI in the live execution hot path** — AI blackout enforced 09:25–16:00 ET
2. **Hard risk rules are absolute** — budget engine can only reduce risk, never increase above caps
3. **All tick economics from instrument registry** — never hardcode tick_size or point_value
4. **Every trade and skip must be explainable** — decisions reference market_state_snapshot_id
5. **"Do nothing" is a valid successful outcome** — skip_tracker grades no-trade days
6. **Autonomy earned by competence, not time** — phase readiness scores, not session count alone
7. **IBKR is the v1 broker** — adapter-based, but v1 implementation is explicitly IBKR

## Running locally

```bash
cp .env.example .env   # Edit with your credentials
docker compose up -d   # Starts engine, dashboard, postgres, redis
```

- API: http://localhost:8000
- Dashboard: http://localhost:3000
- Health: http://localhost:8000/health

## Running tests

```bash
cd /Users/srinivasthammanaboina/Projects/TradeOS
python3 -c "import sys; sys.path.insert(0,'.'); from engine.instruments.registry import InstrumentRegistry; r = InstrumentRegistry(); r.load(); print('OK:', r.all_roots)"
```

Note: `ib_insync` requires `pip install` — the IBKR adapter modules won't import without it.

## Coding conventions

- Python: asyncio everywhere, `asyncpg` for DB (no ORM), dataclasses for models, Pydantic v2 strict for schemas
- Imports: absolute (`from engine.domain.enums import ...`)
- Logging: `logger = logging.getLogger(__name__)` in every module
- DB: All queries via `async with db_pool.acquire() as conn`
- Rules: YAML in `engine/rules/`, loaded and validated at startup
- Tests: `tests/unit/`, `tests/integration/`, `tests/smoke/`

## Session windows (ET)

| Window | Time | Default mode |
|--------|------|-------------|
| Globex overnight | 6PM–9AM | observation |
| Pre-open | 9AM–9:30AM | observation |
| Opening drive | 9:30–10:15AM | full (opening playbooks only) |
| Mid-morning | 10:15–11:30AM | full |
| Lunch | 11:30AM–1PM | reduced |
| Afternoon | 1–3:30PM | full |
| Settlement | 3:30–4PM | restricted |
| Post-close | 4–6PM | blocked |

## v1 instruments

| Root | Tick Size | Tick Value | Point Value | Student Max |
|------|-----------|------------|-------------|-------------|
| MES | 0.25 | $1.25 | $5.00 | 2 |
| MNQ | 0.25 | $0.50 | $2.00 | 2 |
| ES | 0.25 | $12.50 | $50.00 | 0 (blocked) |
| NQ | 0.25 | $5.00 | $20.00 | 0 (blocked) |

## Reference documents

- [Futures Scope v1](docs/futures_scope_v1.md)
- [Broker Policy v1](docs/futures_broker_policy_v1.md)
- [Replay Strategy v1](docs/futures_replay_strategy_v1.md)
- [Hardening Checklist](docs/hardening_checklist.md)
- Blueprint v2: `tradeos_futures_requirements_and_development_v2.md`
- Selfclone reference: `/Users/srinivasthammanaboina/Projects/lotto-clone-tradebot/selfclone`
