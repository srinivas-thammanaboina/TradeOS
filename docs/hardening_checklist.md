# TradeOS — Live-Trading Hardening Checklist

> Phase 0 Task 0.3 — Items must be completed or deferred with rationale before futures rollout.

---

## Completed

- [x] **Real dependency-backed `/health`** — DB with latency, Redis with latency, broker status, active plan, halt state
- [x] **Docker healthchecks** — Engine, DB, and Redis all have healthcheck directives in docker-compose.yml
- [x] **Pagination** — Journal and memory/sessions endpoints support `limit` and `offset` parameters
- [x] **Config-driven settings** — All thresholds load from env vars and YAML, no hardcoded values in strategy code
- [x] **Instrument registry** — All tick economics from specs.yaml, not hardcoded
- [x] **Session windows** — Configurable in session_windows.yaml, not implied in code
- [x] **Event blackout config** — Tier-1/Tier-2 events with pre/post blackout windows in YAML

## Deferred with Rationale

- [ ] **CSRF token validation on POST/PUT/DELETE**
  - **Rationale**: v1 is single-user, JWT-authenticated, httpOnly cookie with SameSite=lax. CSRF risk is minimal for this threat model. Will implement before multi-user or public deployment.
  - **Tracking**: Add CSRF middleware when dashboard moves to production domain with external access.

- [ ] **Real dashboard ACK pub/sub via Redis**
  - **Rationale**: WebSocket is already the primary real-time channel. Redis pub/sub for ACK is an optimization for multi-instance deployments which is not needed in v1 single-engine mode.
  - **Tracking**: Implement when scaling to multiple engine instances.

- [ ] **Reduced polling when WebSocket is available**
  - **Rationale**: React Query polling at 5s intervals is acceptable for v1 with <10 concurrent requests. WebSocket already handles critical real-time updates (fills, state changes). Optimization deferred to dashboard v2.

- [ ] **Real data on retrospection per-trade screen**
  - **Rationale**: Retrospection module is scaffolded but not yet integrated with Claude for futures review. Will be wired when Phase 6+ retrospection is implemented.
