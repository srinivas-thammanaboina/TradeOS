"""Unit tests for RiskBudgetEngine."""

import sys
sys.path.insert(0, ".")

from engine.instruments.registry import InstrumentRegistry
from engine.risk.budget_engine import RiskBudgetEngine


class MockSettings:
    MAX_DAILY_LOSS = 500.0
    BOT_PHASE = "student"


def _make_engine():
    reg = InstrumentRegistry()
    reg.load()
    return RiskBudgetEngine(MockSettings(), reg)


def test_normal_budget():
    e = _make_engine()
    b = e.compute_session_budget(25000, market_state_mode="full")
    assert b.budget_mode == "normal"
    assert b.session_budget_total == 500.0  # min(500, 25000*0.02)


def test_reduced_market_state():
    e = _make_engine()
    b = e.compute_session_budget(25000, market_state_mode="reduced")
    assert b.budget_mode == "reduced"
    assert b.session_budget_total == 350.0  # 500 * 0.7


def test_blocked_market_state():
    e = _make_engine()
    b = e.compute_session_budget(25000, market_state_mode="blocked")
    assert b.budget_mode == "blocked"
    assert b.session_budget_total == 0


def test_degraded_health():
    e = _make_engine()
    b = e.compute_session_budget(25000, bot_health_tier="degraded")
    assert b.session_budget_total == 300.0  # 500 * 0.6


def test_critical_health_blocks():
    e = _make_engine()
    b = e.compute_session_budget(25000, bot_health_tier="critical")
    assert b.budget_mode == "blocked"
    assert b.session_budget_total == 0


def test_mes_allocation_12_tick_stop():
    e = _make_engine()
    a = e.compute_trade_allocation("MES", 12, playbook_confidence=0.7, state_confidence=0.6,
                                    spread_quality="healthy", session_budget_remaining=500.0)
    assert a.decision == "allocate_full"
    assert a.allocated_qty == 2  # Student max
    assert a.commission_estimate > 0
    assert a.net_risk_dollars > 0


def test_es_student_blocked():
    e = _make_engine()
    a = e.compute_trade_allocation("ES", 12, session_budget_remaining=500.0, phase="student")
    assert a.decision == "skip"
    assert "phase_max=0" in a.reason


def test_unstable_spread_skip():
    e = _make_engine()
    a = e.compute_trade_allocation("MES", 12, spread_quality="unstable", session_budget_remaining=500.0)
    assert a.decision == "skip"
    assert "spread_unstable" in a.reason


def test_low_confidence_probe():
    e = _make_engine()
    a = e.compute_trade_allocation("MES", 12, playbook_confidence=0.3, state_confidence=0.3,
                                    spread_quality="healthy", session_budget_remaining=500.0)
    assert a.decision in ("allocate_half", "allocate_probe")
    assert a.allocated_qty >= 1


def test_no_budget_skip():
    e = _make_engine()
    a = e.compute_trade_allocation("MES", 12, session_budget_remaining=0.0)
    assert a.decision == "skip"


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} budget engine tests passed")
