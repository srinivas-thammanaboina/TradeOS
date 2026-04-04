"""Unit tests for SessionCalendarService — session windows and event blackouts."""

import sys
sys.path.insert(0, ".")

from datetime import datetime, time
import pytz

from engine.broker.ibkr_calendar import SessionCalendarService

et = pytz.timezone("America/New_York")


def _svc():
    s = SessionCalendarService(timezone_str="America/New_York")
    s.load_config()
    return s


def _t(h, m=0):
    return et.localize(datetime(2025, 4, 3, h, m))


def test_globex_overnight():
    assert _svc().get_current_session_tag(_t(8, 0)) == "globex_overnight"
    assert _svc().get_current_session_tag(_t(20, 0)) == "globex_overnight"


def test_pre_open():
    assert _svc().get_current_session_tag(_t(9, 15)) == "pre_open"


def test_opening_drive():
    assert _svc().get_current_session_tag(_t(9, 45)) == "opening_drive"


def test_mid_morning():
    assert _svc().get_current_session_tag(_t(10, 30)) == "mid_morning"


def test_lunch():
    assert _svc().get_current_session_tag(_t(12, 0)) == "lunch"


def test_afternoon():
    assert _svc().get_current_session_tag(_t(14, 0)) == "afternoon"


def test_settlement():
    assert _svc().get_current_session_tag(_t(15, 45)) == "settlement_close"


def test_post_close():
    assert _svc().get_current_session_tag(_t(17, 0)) == "post_close_maintenance"


def test_session_mode_blocked_post_close():
    assert _svc().get_session_mode(_t(17, 0)) == "blocked"


def test_session_mode_reduced_lunch():
    assert _svc().get_session_mode(_t(12, 0)) == "reduced"


def test_event_blackout_cpi_pre():
    s = _svc()
    r = s.is_in_event_blackout("CPI", time(8, 30), _t(8, 15))
    assert r["in_blackout"] == True
    assert r["phase"] == "pre"


def test_event_blackout_cpi_post():
    s = _svc()
    r = s.is_in_event_blackout("CPI", time(8, 30), _t(8, 35))
    assert r["in_blackout"] == True
    assert r["phase"] == "post"


def test_event_blackout_cpi_clear():
    s = _svc()
    r = s.is_in_event_blackout("CPI", time(8, 30), _t(9, 0))
    assert r["in_blackout"] == False


def test_flatten_for_tier1():
    s = _svc()
    assert s.should_flatten_for_event("CPI") == True
    assert s.should_flatten_for_event("FOMC_MINUTES") == False


def test_tier1_event_types():
    s = _svc()
    types = s.get_tier1_event_types()
    assert "CPI" in types
    assert "NFP" in types
    assert "FOMC_RATE_DECISION" in types


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} session calendar tests passed")
