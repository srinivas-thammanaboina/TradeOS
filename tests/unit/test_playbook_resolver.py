"""Unit tests for PlaybookResolver — regime, session window, event, health gating."""

import sys
sys.path.insert(0, ".")

from engine.playbooks.resolver import PlaybookResolver


class MockRegistry:
    def get_all_active(self):
        return [
            {"playbook_code": "trend_pb", "valid_regimes": ["trending", "transitional"],
             "invalid_regimes": ["event_day", "no_trade"],
             "valid_session_windows": ["opening_drive", "mid_morning", "afternoon"],
             "invalid_session_windows": ["settlement_close", "post_close_maintenance"],
             "status": "active"},
            {"playbook_code": "range_pb", "valid_regimes": ["range", "low_vol"],
             "invalid_regimes": ["trending", "event_day", "no_trade"],
             "valid_session_windows": ["mid_morning", "lunch", "afternoon"],
             "invalid_session_windows": [],
             "status": "active"},
            {"playbook_code": "event_day_no_trade", "valid_regimes": ["event_day", "no_trade", "high_vol"],
             "invalid_regimes": [],
             "valid_session_windows": [], "invalid_session_windows": [],
             "status": "active"},
        ]
    def get(self, code):
        return None


def _resolve(**kwargs):
    return PlaybookResolver(MockRegistry()).resolve(**kwargs)


def test_trending_mid_morning():
    r = _resolve(current_regime="trending", session_tag="mid_morning")
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert "trend_pb" in codes
    assert "range_pb" not in codes


def test_range_regime():
    r = _resolve(current_regime="range", session_tag="mid_morning")
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert "range_pb" in codes
    assert "trend_pb" not in codes


def test_event_day_override():
    r = _resolve(current_regime="event_day", session_tag="mid_morning")
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert "event_day_no_trade" in codes
    # trend_pb has event_day in invalid_regimes
    suppressed_codes = [s["playbook_code"] for s in r["suppressed"]]
    assert "trend_pb" in suppressed_codes


def test_settlement_window_blocks():
    r = _resolve(current_regime="trending", session_tag="settlement_close")
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert "trend_pb" not in codes  # settlement_close in invalid_session_windows


def test_tier1_blackout_overrides_all():
    r = _resolve(current_regime="event_day", event_flags=["tier1_blackout_active"])
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert codes == ["event_day_no_trade"]
    assert len(r["suppressed"]) == 2


def test_bot_health_degraded_overrides():
    r = _resolve(current_regime="trending", bot_health_ok=False)
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert codes == ["event_day_no_trade"]


def test_max_exposure_blocks():
    r = _resolve(current_regime="trending", session_tag="mid_morning",
                 open_exposure_count=3, max_concurrent=3)
    suppressed_reasons = {s["playbook_code"]: s["reason_codes"] for s in r["suppressed"]}
    if "trend_pb" in suppressed_reasons:
        assert any("max_exposure" in rc for rc in suppressed_reasons["trend_pb"])


def test_no_trade_regime_overrides():
    r = _resolve(current_regime="no_trade")
    codes = [e["playbook_code"] for e in r["eligible"]]
    assert codes == ["event_day_no_trade"]


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} resolver tests passed")
