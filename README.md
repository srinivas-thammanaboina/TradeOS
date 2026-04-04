# TradeOS

> A disciplined, scalable **futures trading operating system** that grows from supervised execution into governed autonomy.

TradeOS (formerly SELF.CLONE) is not an indicator bot. It is a market operating system with five permanent jobs:

1. **Classify market state** — what kind of session is this?
2. **Enable or suppress playbooks** — which strategies are eligible?
3. **Allocate bounded risk** — tick-based sizing from instrument economics
4. **Execute with quality controls** — bracket/OCO orders with execution quality governance
5. **Learn through governed experiments** — no rule changes without evidence

## System Architecture

![TradeOS System Architecture](tradeos_architecture.png)

## Tech Stack

- **Engine**: Python 3.12 / FastAPI / asyncio
- **Dashboard**: React 18 / TypeScript / Vite / Tailwind
- **Database**: PostgreSQL 15 (asyncpg)
- **Cache/Events**: Redis 7
- **Broker**: Interactive Brokers (IB Gateway) — adapter-based
- **AI**: Anthropic Claude (post-session only, never in the live execution path)
- **Infra**: Docker Compose / Nginx

## v1 Scope

- **Instruments**: MES (Micro S&P), MNQ (Micro Nasdaq) — micros only
- **Session**: RTH (9:30 AM – 4:00 PM ET), flat by EOD
- **Broker**: IBKR first, adapter-based for future evaluation
- **Mode**: Paper trading → micro live (competence gated)

## Quick Start

```bash
cp .env.example .env
# Edit .env with your credentials
docker compose up -d
```

> **Note**: Docker Compose starts the engine, dashboard, Postgres, and Redis. IB Gateway must be running separately (local or Docker) for broker connectivity. The engine starts without broker and connects when Gateway is available. Anthropic API key is optional — only needed for post-session AI review features.

Dashboard: http://localhost:3000
API: http://localhost:8000
Health: http://localhost:8000/health

## Project Structure

```
engine/
  main.py              # Startup orchestrator
  config.py            # All settings from env vars
  scheduler.py         # RTH-based daily/weekly jobs
  domain/              # Enums, models, schemas, AI policy
  instruments/         # Instrument specs (tick economics)
  contracts/           # Contract lifecycle / rollover
  market_state/        # Feature extraction, classifier, snapshots
  playbooks/           # Registry, resolver, seed playbooks
  risk/                # Risk manager, halts, exposure limits
  execution/           # Trigger evaluator (more coming in Phase 5)
  planning/            # Plan parser, validator, executable plan builder
  retrospection/       # EOD review, debate engine
  memory/              # Pattern library, retrieval
  health/              # Bot health governor (penalty-based)
  quality/             # Execution quality tracking
  experiments/         # Experiment lifecycle
  analytics/           # Readiness scoring, exports
  broker/              # Adapter interfaces
  api/                 # FastAPI routes
  rules/               # YAML rule files
  storage/             # DB pool + SQL migrations
dashboard/             # React SPA
infra/                 # Nginx, compose overrides, deploy
docs/                  # Scope, broker policy, replay strategy, hardening
```

## Non-Negotiable Constraints

- No AI in the live execution hot path
- Hard risk rules are absolute — models can only reduce risk, never increase it
- Every trade and every skip must be explainable
- "Do nothing" is a valid successful outcome
- Autonomy is earned by competence, not elapsed time

## Documentation

- [Futures Scope v1](docs/futures_scope_v1.md)
- [Broker Policy v1](docs/futures_broker_policy_v1.md)
- [Replay Strategy v1](docs/futures_replay_strategy_v1.md)
- [Hardening Checklist](docs/hardening_checklist.md)
