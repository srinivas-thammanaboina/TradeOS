"""
Playbook eligibility resolver — determines which playbooks are eligible right now.
Checks: regime, session window, event blackout, bot health, exposure, contract health.
Stores eligibility events to DB for audit trail.
event_day_no_trade overrides all others when conditions trigger it.
"""

import json
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


def _parse_jsonb(val) -> list:
    """Parse JSONB field safely."""
    if val is None:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            return json.loads(val)
        except (json.JSONDecodeError, ValueError):
            return []
    return []


class PlaybookResolver:
    """
    Resolves playbook eligibility given current context.
    Safe defaults for dependencies not yet live (bot_health=HEALTHY stub).
    """

    def __init__(self, registry, session_calendar=None, db_pool=None):
        self.registry = registry
        self.calendar = session_calendar
        self.db_pool = db_pool

    def resolve(
        self,
        current_regime: str,
        session_tag: Optional[str] = None,
        event_flags: Optional[list[str]] = None,
        bot_health_ok: bool = True,  # Safe default — replaced when health governor is live
        open_exposure_count: int = 0,
        max_concurrent: int = 3,
        contract_healthy: bool = True,
        current_time: Optional[datetime] = None,
    ) -> dict:
        """
        Resolve eligible playbooks.
        Returns: {"eligible": [...], "suppressed": [...]}
        """
        eligible = []
        suppressed = []
        event_flags = event_flags or []

        # First pass: check if event_day_no_trade should override everything
        no_trade_override = self._check_no_trade_override(
            current_regime, event_flags, bot_health_ok, session_tag,
        )

        for pb in self.registry.get_all_active():
            code = pb["playbook_code"]
            reasons = []

            # If no-trade override is active, only event_day_no_trade passes
            if no_trade_override and code != "event_day_no_trade":
                reasons.append("overridden_by_event_day_no_trade")
                suppressed.append({"playbook_code": code, "reason_codes": reasons})
                continue

            # 1. Regime validity
            valid_regimes = _parse_jsonb(pb.get("valid_regimes"))
            invalid_regimes = _parse_jsonb(pb.get("invalid_regimes"))

            if invalid_regimes and current_regime in invalid_regimes:
                reasons.append(f"regime_{current_regime}_invalid")
            elif valid_regimes and current_regime not in valid_regimes:
                reasons.append(f"regime_{current_regime}_not_valid")

            # 2. Session window check
            if session_tag:
                valid_windows = _parse_jsonb(pb.get("valid_session_windows"))
                invalid_windows = _parse_jsonb(pb.get("invalid_session_windows"))

                if invalid_windows and session_tag in invalid_windows:
                    reasons.append(f"session_{session_tag}_invalid")
                elif valid_windows and session_tag not in valid_windows:
                    reasons.append(f"session_{session_tag}_not_valid")

            # 3. Event blackout check
            if event_flags:
                for event in event_flags:
                    if code == "event_day_only_fade" and "cooldown_active" in event:
                        reasons.append("event_cooldown_not_passed")
                    if code not in ("event_day_only_fade", "event_day_no_trade"):
                        if "blackout_active" in event:
                            reasons.append(f"event_blackout:{event}")

            # 4. Bot health (safe default: True until governor is wired)
            if not bot_health_ok:
                reasons.append("bot_health_degraded")

            # 5. Contract health
            if not contract_healthy:
                reasons.append("contract_unhealthy")

            # 6. Exposure limits
            if open_exposure_count >= max_concurrent:
                reasons.append("max_exposure_reached")

            # 7. event_day_no_trade special handling
            if code == "event_day_no_trade":
                if no_trade_override:
                    eligible.append({"playbook_code": code, "reason_codes": ["no_trade_override_active"]})
                    continue
                elif current_regime in ("event_day", "no_trade", "high_vol"):
                    eligible.append({"playbook_code": code, "reason_codes": ["regime_eligible"]})
                    continue
                else:
                    suppressed.append({"playbook_code": code, "reason_codes": ["no_event_conditions"]})
                    continue

            if reasons:
                suppressed.append({"playbook_code": code, "reason_codes": reasons})
            else:
                eligible.append({"playbook_code": code, "reason_codes": []})

        logger.info(
            "Playbook resolution: regime=%s window=%s → %d eligible, %d suppressed",
            current_regime, session_tag, len(eligible), len(suppressed),
        )
        return {"eligible": eligible, "suppressed": suppressed}

    async def resolve_and_store(
        self, session_id: int, market_state_snapshot_id: Optional[int] = None, **kwargs
    ) -> dict:
        """Resolve and persist eligibility events to DB for audit."""
        result = self.resolve(**kwargs)

        if self.db_pool:
            async with self.db_pool.acquire() as conn:
                for item in result["eligible"] + result["suppressed"]:
                    code = item["playbook_code"]
                    pb = self.registry.get(code)
                    pb_id = pb["id"] if pb else None
                    is_eligible = item in result["eligible"]

                    await conn.execute(
                        """INSERT INTO playbook_eligibility_events
                           (session_id, playbook_id, eligible, reason_codes, market_state_snapshot_id)
                           VALUES ($1, $2, $3, $4, $5)""",
                        session_id,
                        pb_id,
                        is_eligible,
                        json.dumps(item["reason_codes"]),
                        market_state_snapshot_id,
                    )

        return result

    def _check_no_trade_override(
        self, regime: str, event_flags: list[str], bot_health_ok: bool, session_tag: Optional[str],
    ) -> bool:
        """
        Check if event_day_no_trade should override all other playbooks.
        Triggers on: no_trade regime, Tier-1 blackout, bot health critical, blocked session.
        """
        if regime == "no_trade":
            return True
        if not bot_health_ok:
            return True
        if any("tier1_blackout" in f for f in event_flags):
            return True
        if session_tag in ("post_close_maintenance",):
            return True
        return False
