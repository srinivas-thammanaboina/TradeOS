"""
Execution quality tracking for TradeOS Futures.
Captures per-order quality metrics, grades execution, and maintains rolling history
for the execution quality governor to use in gating decisions.
"""

import logging
import time as time_mod
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ExecutionQualityRecord:
    spread_at_decision: Optional[float] = None
    mid_at_decision: Optional[float] = None
    fill_price: Optional[float] = None
    slippage_ticks: Optional[int] = None
    fill_latency_ms: Optional[int] = None
    adverse_excursion_30s_ticks: Optional[int] = None
    quality_grade: Optional[str] = None
    reject: bool = False
    cancel_replace: bool = False


@dataclass
class DecisionContext:
    """Captured at decision time, before order submission."""
    decision_time_ms: float = 0.0  # monotonic timestamp
    spread: Optional[float] = None
    mid_price: Optional[float] = None
    bid: Optional[float] = None
    ask: Optional[float] = None


class ExecutionQualityService:
    """
    Tracks and grades execution quality for every order.
    Maintains a rolling window of recent fills for the governor.
    """

    def __init__(self, db_pool, instrument_registry, rolling_window_size: int = 20):
        self.db_pool = db_pool
        self.registry = instrument_registry
        self._rolling_window_size = rolling_window_size
        self._recent_records: deque[ExecutionQualityRecord] = deque(maxlen=rolling_window_size)
        self._reject_count: int = 0
        self._cancel_replace_count: int = 0

    def capture_decision_context(self, quote: dict) -> DecisionContext:
        """Capture market data at the moment of trade decision. Call BEFORE order submission."""
        bid = quote.get("bid")
        ask = quote.get("ask")
        spread = (ask - bid) if bid and ask else None
        mid = (bid + ask) / 2 if bid and ask else quote.get("last")
        return DecisionContext(
            decision_time_ms=time_mod.monotonic() * 1000,
            spread=spread, mid_price=mid, bid=bid, ask=ask,
        )

    def compute_quality(
        self,
        instrument_root: str,
        context: DecisionContext,
        fill_price: float,
        fill_time_ms: float,
    ) -> ExecutionQualityRecord:
        """Compute execution quality from decision context and fill data."""
        spec = self.registry.get(instrument_root)
        tick_size = float(spec.tick_size) if spec else 0.25

        mid = context.mid_price or fill_price
        slippage = abs(fill_price - mid)
        slippage_ticks = int(slippage / tick_size) if tick_size > 0 else 0
        fill_latency_ms = int(fill_time_ms - context.decision_time_ms) if context.decision_time_ms > 0 else 0

        # Grade
        if slippage_ticks <= 1 and fill_latency_ms < 500:
            grade = "excellent"
        elif slippage_ticks <= 2 and fill_latency_ms < 1000:
            grade = "good"
        elif slippage_ticks <= 4:
            grade = "acceptable"
        elif slippage_ticks <= 8:
            grade = "poor"
        else:
            grade = "critical"

        record = ExecutionQualityRecord(
            spread_at_decision=context.spread,
            mid_at_decision=context.mid_price,
            fill_price=fill_price,
            slippage_ticks=slippage_ticks,
            fill_latency_ms=fill_latency_ms,
            quality_grade=grade,
        )
        self._recent_records.append(record)
        return record

    def record_reject(self) -> None:
        """Record an order rejection for quality tracking."""
        self._reject_count += 1
        self._recent_records.append(ExecutionQualityRecord(reject=True, quality_grade="critical"))

    def record_cancel_replace(self) -> None:
        """Record a cancel/replace for quality tracking."""
        self._cancel_replace_count += 1

    async def record(
        self, session_id: int, decision_id: int, order_id: int,
        instrument_root: str, contract_symbol: str,
        record: ExecutionQualityRecord,
    ) -> None:
        """Persist execution quality record to DB."""
        if not self.db_pool:
            return
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO execution_quality
                   (session_id, decision_id, order_id, instrument_root, contract_symbol,
                    spread_at_decision, mid_at_decision, fill_price,
                    slippage_ticks, fill_latency_ms, adverse_excursion_30s_ticks, quality_grade)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
                session_id, decision_id, order_id, instrument_root, contract_symbol,
                record.spread_at_decision, record.mid_at_decision, record.fill_price,
                record.slippage_ticks, record.fill_latency_ms,
                record.adverse_excursion_30s_ticks, record.quality_grade,
            )

    # ── Rolling Window Analytics ────────────────────────────────

    @property
    def avg_slippage_ticks(self) -> float:
        fills = [r for r in self._recent_records if r.slippage_ticks is not None and not r.reject]
        if not fills:
            return 0.0
        return sum(r.slippage_ticks for r in fills) / len(fills)

    @property
    def avg_fill_latency_ms(self) -> float:
        fills = [r for r in self._recent_records if r.fill_latency_ms is not None and not r.reject]
        if not fills:
            return 0.0
        return sum(r.fill_latency_ms for r in fills) / len(fills)

    @property
    def poor_fill_rate(self) -> float:
        """Fraction of recent fills graded poor or critical."""
        fills = [r for r in self._recent_records if r.quality_grade]
        if not fills:
            return 0.0
        poor = sum(1 for r in fills if r.quality_grade in ("poor", "critical"))
        return poor / len(fills)

    @property
    def reject_rate(self) -> float:
        total = len(self._recent_records)
        if total == 0:
            return 0.0
        return sum(1 for r in self._recent_records if r.reject) / total

    @property
    def recent_grades(self) -> dict:
        """Count of each grade in the rolling window."""
        counts: dict[str, int] = {}
        for r in self._recent_records:
            if r.quality_grade:
                counts[r.quality_grade] = counts.get(r.quality_grade, 0) + 1
        return counts

    def reset(self) -> None:
        self._recent_records.clear()
        self._reject_count = 0
        self._cancel_replace_count = 0
