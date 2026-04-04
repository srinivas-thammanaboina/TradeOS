"""Unit tests for BotHealthGovernor — penalty-based 4-tier model."""

import sys
sys.path.insert(0, ".")

from engine.health.governor import BotHealthGovernor


def test_healthy_by_default():
    hg = BotHealthGovernor(None)
    s = hg.compute_health()
    assert s.tier == "healthy"
    assert s.recommended_action == "allow"
    assert hg.is_healthy


def test_single_penalty_degraded():
    hg = BotHealthGovernor(None)
    hg.add_penalty("broker_disconnect")  # +25
    s = hg.compute_health()
    assert s.tier == "degraded"
    assert s.recommended_action == "reduce_size"


def test_multiple_penalties_critical():
    hg = BotHealthGovernor(None)
    hg.add_penalty("broker_disconnect")  # +25
    hg.add_penalty("reconciliation_mismatch")  # +30
    s = hg.compute_health()
    assert s.penalty_points == 55
    assert s.tier == "critical"
    assert s.recommended_action == "block_trade"


def test_emergency_tier():
    hg = BotHealthGovernor(None)
    hg.add_penalty("broker_disconnect")  # +25
    hg.add_penalty("reconciliation_mismatch")  # +30
    hg.add_penalty("data_stale")  # +15
    hg.add_penalty("repeated_rejects")  # +20
    s = hg.compute_health()
    assert s.penalty_points == 90
    assert s.tier == "emergency"
    assert s.recommended_action == "halt_system"


def test_clear_penalty():
    hg = BotHealthGovernor(None)
    hg.add_penalty("data_stale")
    hg.clear_penalty("data_stale")
    s = hg.compute_health()
    assert s.tier == "healthy"


def test_decay():
    hg = BotHealthGovernor(None)
    hg.add_penalty("broker_disconnect")  # +25
    hg.add_penalty("data_stale")  # +15 → total 40 = degraded
    hg.decay_penalties(0.5)  # 50% decay → ~20 = healthy
    s = hg.compute_health()
    assert s.tier == "healthy"


def test_is_healthy_property():
    hg = BotHealthGovernor(None)
    assert hg.is_healthy
    hg.add_penalty("reconciliation_mismatch")  # +30
    hg.compute_health()
    assert not hg.is_healthy


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"  PASS: {t.__name__}")
    print(f"\nAll {len(tests)} health governor tests passed")
