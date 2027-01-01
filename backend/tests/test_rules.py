"""Tests for fixed recovery rules."""

from app.services.rules import lookup_rule


def test_known_demo_rules() -> None:
    assert lookup_rule("DemoServiceDown").action == "restart"
    assert lookup_rule("DemoVolumeNearlyFull").action == "rotate_logs"


def test_host_and_unknown_alerts_are_observe_only() -> None:
    for alert in ("HostHighCPU", "HostHighMemory", "HostDiskSpaceLow", "CompletelyUnknown"):
        assert lookup_rule(alert).action is None
