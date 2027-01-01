"""Fixed alert-to-action recovery rules. Never trusts action labels from webhooks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ActionName = Literal["restart", "rotate_logs"]


@dataclass(frozen=True)
class RecoveryRule:
    alert_name: str
    action: ActionName | None
    description: str


RULES: dict[str, RecoveryRule] = {
    "DemoServiceDown": RecoveryRule(
        alert_name="DemoServiceDown",
        action="restart",
        description="Restart the crashed allowlisted demo service container.",
    ),
    "DemoVolumeNearlyFull": RecoveryRule(
        alert_name="DemoVolumeNearlyFull",
        action="rotate_logs",
        description="Rotate logs and remove filler files from the dedicated demo volume.",
    ),
    "HostHighCPU": RecoveryRule(
        alert_name="HostHighCPU",
        action=None,
        description="Observe only; platform never executes actions against the host.",
    ),
    "HostHighMemory": RecoveryRule(
        alert_name="HostHighMemory",
        action=None,
        description="Observe only; platform never executes actions against the host.",
    ),
    "HostDiskSpaceLow": RecoveryRule(
        alert_name="HostDiskSpaceLow",
        action=None,
        description="Observe only; platform never deletes or modifies host files.",
    ),
}

DEFAULT_RULE = RecoveryRule(
    alert_name="unknown",
    action=None,
    description="Unknown alert; recorded for observation only.",
)


def lookup_rule(alert_name: str) -> RecoveryRule:
    """Return the fixed recovery rule for a given alert name."""
    return RULES.get(alert_name, DEFAULT_RULE)
