"""
Bot Health Governor for TradeOS Futures.
v2: Penalty-based health model with configurable tiers.
  Healthy:   0-20  => proceed normally
  Degraded: 21-50  => reduce size
  Critical: 51-80  => block new entries
  Emergency: 81+   => flatten all
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

from engine.domain.enums import HealthAction

logger = logging.getLogger(__name__)

# Default penalty weights (configurable via YAML in production)
DEFAULT_PENALTIES = {
    "data_stale": 15,
    "broker_disconnect": 25,
    "broker_ack_failure": 20,
    "db_latency_high": 10,
    "redis_unhealthy": 10,
    "reconciliation_mismatch": 30,
    "repeated_rejects": 20,
    "quote_staleness": 15,
    "scheduler_failure": 10,
    "manual_override_spike": 5,
}

# Health tiers
TIER_HEALTHY = 20
TIER_DEGRADED = 50
TIER_CRITICAL = 80


@dataclass
class HealthScore:
    penalty_points: int = 0
    tier: str = "healthy"  # healthy | degraded | critical | emergency
    recommended_action: str = "allow"
    active_penalties: dict = field(default_factory=dict)
    # Sub-scores for dashboard
    data_freshness: float = 1.0
    broker_connectivity: float = 1.0
    db_latency: float = 1.0
    redis_health: float = 1.0
    reconciliation: float = 1.0


def _classify_tier(points: int) -> tuple[str, str]:
    """Returns (tier, recommended_action) for given penalty points."""
    if points <= TIER_HEALTHY:
        return "healthy", "allow"
    elif points <= TIER_DEGRADED:
        return "degraded", "reduce_size"
    elif points <= TIER_CRITICAL:
        return "critical", "block_trade"
    else:
        return "emergency", "halt_system"


class BotHealthGovernor:
    """
    Monitors bot health using penalty-based scoring.
    Each unhealthy signal adds configured penalty points.
    Score decays or resets according to policy.
    """

    def __init__(self, db_pool, penalty_config: Optional[dict] = None):
        self.db_pool = db_pool
        self._penalties = penalty_config or DEFAULT_PENALTIES
        self._active_penalties: dict[str, int] = {}
        self._last_score = HealthScore()

    def add_penalty(self, signal: str) -> None:
        """Add a penalty for an unhealthy signal."""
        points = self._penalties.get(signal, 10)
        self._active_penalties[signal] = self._active_penalties.get(signal, 0) + points
        logger.warning("Health penalty added: %s (+%d points)", signal, points)

    def clear_penalty(self, signal: str) -> None:
        """Clear penalty when signal resolves."""
        if signal in self._active_penalties:
            del self._active_penalties[signal]
            logger.info("Health penalty cleared: %s", signal)

    def decay_penalties(self, decay_pct: float = 0.1) -> None:
        """Decay all active penalties by a percentage (called periodically)."""
        for signal in list(self._active_penalties):
            self._active_penalties[signal] = max(
                0, int(self._active_penalties[signal] * (1.0 - decay_pct))
            )
            if self._active_penalties[signal] <= 0:
                del self._active_penalties[signal]

    def compute_health(self) -> HealthScore:
        """Compute current health score from active penalties."""
        total_points = sum(self._active_penalties.values())
        tier, action = _classify_tier(total_points)

        self._last_score = HealthScore(
            penalty_points=total_points,
            tier=tier,
            recommended_action=action,
            active_penalties=dict(self._active_penalties),
        )
        return self._last_score

    async def record_anomaly(
        self, session_id: int, anomaly_type: str,
        severity: str = "info", component: Optional[str] = None,
        details: Optional[dict] = None,
    ) -> None:
        """Record an anomaly event to DB."""
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO anomaly_events (session_id, anomaly_type, severity, component, details)
                   VALUES ($1, $2, $3, $4, $5)""",
                session_id, anomaly_type, severity, component, details,
            )

    @property
    def is_healthy(self) -> bool:
        return self._last_score.penalty_points <= TIER_HEALTHY

    @property
    def current_tier(self) -> str:
        return self._last_score.tier

    @property
    def current_action(self) -> str:
        return self._last_score.recommended_action
