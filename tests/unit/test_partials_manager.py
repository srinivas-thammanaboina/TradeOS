"""Unit tests for PartialsManager — tick-based partial exits."""

import sys
sys.path.insert(0, ".")

from engine.execution.partials_manager import PartialsManager, ExitLevelConfig


pm = PartialsManager()


def test_partial_triggered_at_50pct_target():
    """MES: 12 tick profit on 24 tick target → L0 (50%) triggers."""
    r = pm.evaluate(5500.0, 5512.0, 3, 3, 24, 0.25,
                    [ExitLevelConfig(0.50, 0.33)], [], "long")
    assert r is not None
    assert r.should_exit
    assert r.contracts_to_exit == 1
    assert r.contracts_remaining == 2
    assert r.level_index == 0


def test_not_triggered_below_threshold():
    """8 ticks profit < 12 tick threshold."""
    r = pm.evaluate(5500.0, 5502.0, 3, 3, 24, 0.25,
                    [ExitLevelConfig(0.50, 0.33)], [], "long")
    assert r is None


def test_short_side_partial():
    """Short: entry 5500, current 5488 = 48 ticks profit."""
    r = pm.evaluate(5500.0, 5488.0, 2, 2, 24, 0.25,
                    [ExitLevelConfig(0.50, 0.50)], [], "short")
    assert r is not None
    assert r.should_exit
    assert r.contracts_to_exit == 1


def test_runner_preservation():
    """Only 1 contract remaining — no partial allowed."""
    r = pm.evaluate(5500.0, 5512.0, 1, 1, 24, 0.25,
                    [ExitLevelConfig(0.50, 1.0)], [], "long")
    assert r is None


def test_already_filled_level_skipped():
    """Level 0 already filled — should check level 1."""
    r = pm.evaluate(5500.0, 5524.0, 3, 2, 24, 0.25,
                    [ExitLevelConfig(0.50, 0.33), ExitLevelConfig(1.00, 0.33)],
                    [0], "long")
    assert r is not None
    assert r.level_index == 1


def test_multi_level():
    """Both levels should trigger sequentially."""
    # First call: L0
    r1 = pm.evaluate(5500.0, 5512.0, 3, 3, 24, 0.25,
                     [ExitLevelConfig(0.50, 0.33), ExitLevelConfig(1.00, 0.33)],
                     [], "long")
    assert r1.level_index == 0

    # Second call: L0 filled, L1
    r2 = pm.evaluate(5500.0, 5524.0, 3, 2, 24, 0.25,
                     [ExitLevelConfig(0.50, 0.33), ExitLevelConfig(1.00, 0.33)],
                     [0], "long")
    assert r2.level_index == 1


def test_zero_pnl_no_partial():
    r = pm.evaluate(5500.0, 5500.0, 3, 3, 24, 0.25,
                    [ExitLevelConfig(0.50, 0.33)], [], "long")
    assert r is None


def test_negative_pnl_no_partial():
    r = pm.evaluate(5500.0, 5490.0, 3, 3, 24, 0.25,
                    [ExitLevelConfig(0.50, 0.33)], [], "long")
    assert r is None


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} partials tests passed")
