"""Unit tests for MarketStateClassifier — every classifier branch tested."""

import sys
sys.path.insert(0, ".")

from engine.market_state.contracts import MarketStateFeatures
from engine.market_state.classifier import MarketStateClassifier


def _classify(**kwargs):
    c = MarketStateClassifier()
    return c.classify(MarketStateFeatures(**kwargs))


def test_unstable_spread_blocks():
    d = _classify(spread_quality_flag="unstable")
    assert d.regime == "no_trade"
    assert d.trade_mode == "blocked"


def test_critical_latency_blocks():
    d = _classify(latency_quality_flag="critical")
    assert d.regime == "no_trade"
    assert d.trade_mode == "blocked"


def test_event_day():
    d = _classify(event_window_active=True, event_type="CPI")
    assert d.regime == "event_day"
    assert d.trade_mode == "defensive"


def test_trending_up():
    d = _classify(intraday_trend_slope="up", spread_quality_flag="healthy")
    assert d.regime == "trending"
    assert d.trade_mode == "full"


def test_trending_down():
    d = _classify(intraday_trend_slope="down", spread_quality_flag="healthy")
    assert d.regime == "trending"
    assert d.trade_mode == "full"


def test_range():
    d = _classify(intraday_trend_slope="flat")
    assert d.regime == "range"
    assert d.trade_mode == "reduced"


def test_extreme_vol():
    d = _classify(realized_vol_bucket="extreme")
    assert d.regime == "high_vol"
    assert d.trade_mode == "defensive"


def test_low_vol():
    d = _classify(realized_vol_bucket="low")
    assert d.regime == "low_vol"
    assert d.trade_mode == "reduced"


def test_default_transitional():
    d = _classify()
    assert d.regime == "transitional"
    assert d.trade_mode == "reduced"


def test_priority_spread_over_event():
    """Unstable spread takes priority even on event day."""
    d = _classify(spread_quality_flag="unstable", event_window_active=True)
    assert d.regime == "no_trade"


def test_priority_event_over_trend():
    """Event day takes priority over trending."""
    d = _classify(event_window_active=True, intraday_trend_slope="up", spread_quality_flag="healthy")
    assert d.regime == "event_day"


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} classifier tests passed")
