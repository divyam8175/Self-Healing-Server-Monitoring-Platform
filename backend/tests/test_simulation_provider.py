"""Tests for SimulationProvider."""

from app.providers.simulation_provider import SimulationProvider


def test_simulation_break_and_recover(sim_provider: SimulationProvider) -> None:
    assert sim_provider.ping() is True
    sim_provider.break_service("web-api")
    assert sim_provider.check_health("web-api").healthy is False

    result = sim_provider.restart_service("web-api")
    assert result.success is True
    assert result.simulated is True
    assert sim_provider.check_health("web-api").healthy is True


def test_simulation_permanent_failure_persists(sim_provider: SimulationProvider) -> None:
    sim_provider.break_permanently("payment-worker")
    sim_provider.restart_service("payment-worker")
    assert sim_provider.check_health("payment-worker").healthy is False

    sim_provider.reset()
    assert sim_provider.check_health("payment-worker").healthy is True


def test_simulation_disk_fill_and_rotate(sim_provider: SimulationProvider) -> None:
    ratio = sim_provider.fill_disk()
    assert ratio > 0.8
    sim_provider.rotate_logs("log-writer")
    assert sim_provider.disk_usage_ratio() < 0.5
    summary = sim_provider.metrics_summary()
    assert summary.simulated is True
