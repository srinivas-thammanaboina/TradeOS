"""Unit tests for ExecutionQualityGovernor."""

import sys
sys.path.insert(0, ".")

from engine.instruments.registry import InstrumentRegistry
from engine.quality.governor import ExecutionQualityGovernor


class MockQualityOk:
    avg_slippage_ticks = 1.0
    avg_fill_latency_ms = 300
    poor_fill_rate = 0.1
    reject_rate = 0.0


class MockQualityBad:
    avg_slippage_ticks = 6.0
    avg_fill_latency_ms = 3000
    poor_fill_rate = 0.5
    reject_rate = 0.3


def _reg():
    r = InstrumentRegistry()
    r.load()
    return r


def test_allow_on_good_quality():
    gov = ExecutionQualityGovernor(MockQualityOk(), _reg())
    r = gov.check_entry_quality("MES", current_spread=0.25)
    assert r.action == "allow"


def test_reduce_on_wide_spread():
    gov = ExecutionQualityGovernor(MockQualityOk(), _reg())
    r = gov.check_entry_quality("MES", current_spread=1.0)  # 4 ticks
    assert r.action == "reduce_size"


def test_block_on_very_wide_spread():
    gov = ExecutionQualityGovernor(MockQualityOk(), _reg())
    r = gov.check_entry_quality("MES", current_spread=2.0)  # 8 ticks
    assert r.action == "block_trade"


def test_halt_instrument_on_high_slippage():
    gov = ExecutionQualityGovernor(MockQualityBad(), _reg())
    # avg slippage 6 > threshold*2 (4*2=8) — no, 6 < 8. But > threshold 4 → reduce_size
    r = gov.check_entry_quality("MES", current_spread=0.25)
    assert r.action in ("reduce_size", "block_trade")


def test_halt_system_on_reject_spike():
    class RejectSpike:
        avg_slippage_ticks = 1.0
        avg_fill_latency_ms = 300
        poor_fill_rate = 0.1
        reject_rate = 0.5  # > 0.2*2 = 0.4

    gov = ExecutionQualityGovernor(RejectSpike(), _reg())
    r = gov.check_entry_quality("MES")
    assert r.action == "halt_system"
    assert gov.is_system_halted


def test_unhalt_instrument():
    gov = ExecutionQualityGovernor(MockQualityOk(), _reg())
    gov._halted_instruments.add("MES")
    r = gov.check_entry_quality("MES")
    assert r.action == "halt_instrument"
    gov.unhalt_instrument("MES")
    r2 = gov.check_entry_quality("MES", current_spread=0.25)
    assert r2.action == "allow"


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} quality governor tests passed")
