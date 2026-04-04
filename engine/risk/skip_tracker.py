"""
No-trade success accounting for TradeOS Futures.
A disciplined system counts "correctly did nothing" as a success class.
Tracks skip categories, good/bad skips, no-trade day quality.
"""

import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from engine.domain.enums import SkipReason

logger = logging.getLogger(__name__)


@dataclass
class SkipRecord:
    """A single skip decision record."""
    setup_id: str
    instrument_root: str
    skip_reason: str
    playbook_code: Optional[str] = None
    regime: Optional[str] = None
    session_tag: Optional[str] = None
    details: Optional[str] = None


@dataclass
class SessionSkipSummary:
    """Summary of skip behavior for a session."""
    total_skips: int = 0
    by_reason: dict = field(default_factory=dict)
    good_skips: int = 0  # Correctly avoided bad conditions
    trade_count: int = 0
    no_trade_day: bool = False
    no_trade_quality: str = "unknown"  # good | neutral | poor


class SkipTracker:
    """
    Tracks and categorizes skipped trades for the session.
    Feeds into phase readiness scoring and EOD review.
    """

    def __init__(self, db_pool):
        self.db_pool = db_pool
        self._skips: list[SkipRecord] = []
        self._trade_count: int = 0

    def record_skip(
        self,
        setup_id: str,
        instrument_root: str,
        skip_reason: str,
        playbook_code: Optional[str] = None,
        regime: Optional[str] = None,
        session_tag: Optional[str] = None,
        details: Optional[str] = None,
    ) -> None:
        """Record a skipped trade opportunity."""
        record = SkipRecord(
            setup_id=setup_id,
            instrument_root=instrument_root,
            skip_reason=skip_reason,
            playbook_code=playbook_code,
            regime=regime,
            session_tag=session_tag,
            details=details,
        )
        self._skips.append(record)
        logger.info("Skip recorded: %s %s reason=%s", instrument_root, setup_id, skip_reason)

    def record_trade(self) -> None:
        """Record that a trade was taken (for ratio calculation)."""
        self._trade_count += 1

    def get_summary(self) -> SessionSkipSummary:
        """Compute skip summary for the session."""
        by_reason = Counter(s.skip_reason for s in self._skips)

        # Good skips: skips due to legitimate risk/quality reasons
        good_skip_reasons = {
            SkipReason.BLOCKED_BY_MARKET_STATE.value,
            SkipReason.BLOCKED_BY_EVENT_WINDOW.value,
            SkipReason.BLOCKED_BY_EXECUTION_QUALITY.value,
            SkipReason.BLOCKED_BY_BOT_HEALTH.value,
            SkipReason.BLOCKED_BY_RISK_BUDGET.value,
            SkipReason.SPREAD_TOO_WIDE.value,
            SkipReason.CONTRACT_STALE.value,
        }
        good_skips = sum(1 for s in self._skips if s.skip_reason in good_skip_reasons)

        no_trade_day = self._trade_count == 0 and len(self._skips) > 0
        no_trade_quality = "unknown"
        if no_trade_day:
            # Good no-trade day: all skips were for legitimate reasons
            if good_skips == len(self._skips):
                no_trade_quality = "good"
            elif good_skips > len(self._skips) * 0.7:
                no_trade_quality = "neutral"
            else:
                no_trade_quality = "poor"

        return SessionSkipSummary(
            total_skips=len(self._skips),
            by_reason=dict(by_reason),
            good_skips=good_skips,
            trade_count=self._trade_count,
            no_trade_day=no_trade_day,
            no_trade_quality=no_trade_quality,
        )

    async def persist_to_db(self, session_id: int) -> None:
        """Write all skip records and summary to DB."""
        if not self.db_pool:
            return

        summary = self.get_summary()

        async with self.db_pool.acquire() as conn:
            # Write individual skip decisions
            for skip in self._skips:
                await conn.execute(
                    """INSERT INTO trade_decisions
                       (session_id, setup_id, decision_type, instrument_root,
                        skip_reason, rationale)
                       VALUES ($1, $2, 'skip', $3, $4, $5)""",
                    session_id, skip.setup_id, skip.instrument_root,
                    skip.skip_reason, skip.details,
                )

            # Update session with skip metrics
            await conn.execute(
                """UPDATE daily_sessions
                   SET skip_count = $1
                   WHERE id = $2""",
                summary.total_skips, session_id,
            )

        logger.info(
            "Session skip summary: total=%d good=%d trades=%d no_trade=%s quality=%s",
            summary.total_skips, summary.good_skips, summary.trade_count,
            summary.no_trade_day, summary.no_trade_quality,
        )

    def reset(self) -> None:
        """Reset for new session."""
        self._skips.clear()
        self._trade_count = 0
