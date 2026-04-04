"""
Execution Quality Governor for TradeOS Futures.
Sits between allocation and order routing. Can reduce, block, or halt based on
rolling execution quality metrics (slippage, latency, reject rate, spread stability).
"""

import logging
from dataclasses import dataclass
from typing import Optional

from engine.domain.enums import HealthAction

logger = logging.getLogger(__name__)

# Default thresholds (configurable in production)
THRESHOLDS = {
    "max_avg_slippage_ticks": 4,
    "max_avg_latency_ms": 2000,
    "max_poor_fill_rate": 0.4,
    "max_reject_rate": 0.2,
    "max_spread_ticks_for_entry": 3,
    "quote_max_age_ms": 2000,
}


@dataclass
class QualityGateResult:
    """Output of the execution quality gate check."""
    action: str = "allow"  # allow | reduce_size | block_trade | halt_instrument | halt_system
    reason: str = ""
    spread_ok: bool = True
    slippage_ok: bool = True
    latency_ok: bool = True
    reject_rate_ok: bool = True


class ExecutionQualityGovernor:
    """
    Evaluates execution conditions before and during entry.
    Uses rolling window metrics from ExecutionQualityService.
    """

    def __init__(self, quality_service, instrument_registry, thresholds: Optional[dict] = None):
        self.quality = quality_service
        self.registry = instrument_registry
        self.thresholds = thresholds or THRESHOLDS
        self._halted_instruments: set[str] = set()
        self._system_halted = False

    def check_entry_quality(
        self,
        instrument_root: str,
        current_spread: Optional[float] = None,
        current_quote_age_ms: Optional[int] = None,
    ) -> QualityGateResult:
        """
        Pre-entry quality gate. Called after allocation, before order submission.
        Returns action: allow, reduce_size, block_trade, halt_instrument, halt_system.
        """
        result = QualityGateResult()
        reasons = []

        # System halt check
        if self._system_halted:
            return QualityGateResult(action="halt_system", reason="system_halted_by_quality")

        # Instrument halt check
        if instrument_root in self._halted_instruments:
            return QualityGateResult(action="halt_instrument", reason=f"{instrument_root}_halted_by_quality")

        spec = self.registry.get(instrument_root)
        tick_size = float(spec.tick_size) if spec else 0.25

        # 1. Current spread check
        if current_spread is not None:
            spread_ticks = current_spread / tick_size if tick_size > 0 else 0
            max_spread = self.thresholds["max_spread_ticks_for_entry"]
            if spread_ticks > max_spread * 2:
                result.spread_ok = False
                reasons.append(f"spread_critical:{spread_ticks:.1f}t>{max_spread*2}t")
                result.action = "block_trade"
            elif spread_ticks > max_spread:
                result.spread_ok = False
                reasons.append(f"spread_wide:{spread_ticks:.1f}t>{max_spread}t")
                if result.action == "allow":
                    result.action = "reduce_size"

        # 2. Quote freshness check
        if current_quote_age_ms is not None:
            max_age = self.thresholds["quote_max_age_ms"]
            if current_quote_age_ms > max_age * 2:
                reasons.append(f"quote_stale:{current_quote_age_ms}ms>{max_age*2}ms")
                result.action = "block_trade"
            elif current_quote_age_ms > max_age:
                reasons.append(f"quote_aged:{current_quote_age_ms}ms>{max_age}ms")
                if result.action == "allow":
                    result.action = "reduce_size"

        # 3. Rolling slippage check
        avg_slip = self.quality.avg_slippage_ticks
        max_slip = self.thresholds["max_avg_slippage_ticks"]
        if avg_slip > max_slip * 2:
            result.slippage_ok = False
            reasons.append(f"slippage_critical:{avg_slip:.1f}t>{max_slip*2}t")
            self._halted_instruments.add(instrument_root)
            result.action = "halt_instrument"
        elif avg_slip > max_slip:
            result.slippage_ok = False
            reasons.append(f"slippage_high:{avg_slip:.1f}t>{max_slip}t")
            if result.action in ("allow", "reduce_size"):
                result.action = "reduce_size"

        # 4. Rolling latency check
        avg_lat = self.quality.avg_fill_latency_ms
        max_lat = self.thresholds["max_avg_latency_ms"]
        if avg_lat > max_lat * 2:
            result.latency_ok = False
            reasons.append(f"latency_critical:{avg_lat:.0f}ms>{max_lat*2}ms")
            if result.action not in ("halt_instrument", "halt_system"):
                result.action = "block_trade"
        elif avg_lat > max_lat:
            result.latency_ok = False
            reasons.append(f"latency_high:{avg_lat:.0f}ms>{max_lat}ms")
            if result.action == "allow":
                result.action = "reduce_size"

        # 5. Reject rate check
        reject_rate = self.quality.reject_rate
        max_reject = self.thresholds["max_reject_rate"]
        if reject_rate > max_reject * 2:
            result.reject_rate_ok = False
            reasons.append(f"reject_spike:{reject_rate:.2f}>{max_reject*2}")
            self._system_halted = True
            result.action = "halt_system"
        elif reject_rate > max_reject:
            result.reject_rate_ok = False
            reasons.append(f"reject_high:{reject_rate:.2f}>{max_reject}")
            if result.action in ("allow", "reduce_size"):
                result.action = "block_trade"

        # 6. Poor fill rate
        poor_rate = self.quality.poor_fill_rate
        max_poor = self.thresholds["max_poor_fill_rate"]
        if poor_rate > max_poor:
            reasons.append(f"poor_fill_rate:{poor_rate:.2f}>{max_poor}")
            if result.action == "allow":
                result.action = "reduce_size"

        result.reason = "; ".join(reasons) if reasons else "quality_ok"

        if result.action != "allow":
            logger.warning("Quality gate: %s — %s", result.action, result.reason)

        return result

    def unhalt_instrument(self, instrument_root: str) -> None:
        """Manually unhalt an instrument after quality improves."""
        self._halted_instruments.discard(instrument_root)
        logger.info("Instrument unhalted: %s", instrument_root)

    def unhalt_system(self) -> None:
        """Manually unhalt the system."""
        self._system_halted = False
        self._halted_instruments.clear()
        logger.info("System quality halt cleared")

    @property
    def halted_instruments(self) -> set[str]:
        return set(self._halted_instruments)

    @property
    def is_system_halted(self) -> bool:
        return self._system_halted
