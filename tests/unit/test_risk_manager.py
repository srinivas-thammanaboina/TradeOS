"""Unit tests for RiskManager."""

import sys
sys.path.insert(0, ".")

from engine.risk.risk_manager import RiskManager


class MockSettings:
    MAX_DAILY_LOSS = 500.0
    MAX_SESSION_LOSS = 300.0
    MAX_CONSECUTIVE_LOSSES = 3
    MAX_CONCURRENT_POSITIONS = 3
    MAX_POSITIONS_PER_INSTRUMENT = 1
    MAX_DAILY_TRADES = 10
    BOT_PHASE = "student"


def _make_rm(registry=None):
    return RiskManager(MockSettings(), registry)


def test_entry_allowed_basic():
    rm = _make_rm()
    r = rm.check_entry_allowed(1, "MES-1", "MES", 1, None)
    assert r.allowed


def test_daily_halt_blocks():
    rm = _make_rm()
    rm.daily_halt = True
    r = rm.check_entry_allowed(1, "MES-1", "MES", 1, None)
    assert not r.allowed
    assert "daily_halt" in r.reason


def test_daily_loss_cap():
    rm = _make_rm()
    rm.session_pnl = -500.0
    r = rm.check_entry_allowed(1, "MES-1", "MES", 1, None)
    assert not r.allowed
    assert "daily_loss_cap" in r.reason


def test_consecutive_losses():
    rm = _make_rm()
    rm.consecutive_losses = 3
    r = rm.check_entry_allowed(1, "MES-1", "MES", 1, None)
    assert not r.allowed
    assert "consecutive_losses" in r.reason


def test_duplicate_setup():
    rm = _make_rm()
    rm.record_position_opened("MES-1", "MES")
    r = rm.check_entry_allowed(1, "MES-1", "MES", 1, None)
    assert not r.allowed
    assert "duplicate_setup" in r.reason


def test_max_concurrent():
    rm = _make_rm()
    rm.record_position_opened("A", "MES")
    rm.record_position_opened("B", "MNQ")
    rm.record_position_opened("C", "MES")
    r = rm.check_entry_allowed(1, "D", "MES", 1, None)
    assert not r.allowed
    assert "max_positions" in r.reason


def test_max_per_instrument():
    rm = _make_rm()
    rm.record_position_opened("A", "MES")
    r = rm.check_entry_allowed(1, "B", "MES", 1, None)
    assert not r.allowed
    assert "max_per_instrument" in r.reason


def test_position_close_resets_counters():
    rm = _make_rm()
    rm.record_position_opened("A", "MES")
    assert rm._open_positions == 1
    rm.record_position_closed("MES", pnl=10.0)
    assert rm._open_positions == 0
    assert rm.session_pnl == 10.0
    assert rm.consecutive_losses == 0


def test_consecutive_loss_tracking():
    rm = _make_rm()
    rm.record_position_closed("MES", pnl=-10.0)
    rm.record_position_closed("MES", pnl=-5.0)
    assert rm.consecutive_losses == 2
    rm.record_position_closed("MES", pnl=20.0)
    assert rm.consecutive_losses == 0


def test_phase_size_limit():
    from engine.instruments.registry import InstrumentRegistry
    reg = InstrumentRegistry()
    reg.load()
    rm = _make_rm(reg)
    # ES blocked in student phase (max_size=0)
    r = rm.check_entry_allowed(1, "ES-1", "ES", 1, None)
    assert not r.allowed
    assert "phase_size_limit" in r.reason


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} risk manager tests passed")
