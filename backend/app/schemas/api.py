"""Request and response Pydantic v2 schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AlertIn(BaseModel):
    """Single alert item inside an Alertmanager webhook payload."""

    model_config = ConfigDict(extra="allow")

    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: datetime | None = None  # noqa: N815
    endsAt: datetime | None = None  # noqa: N815
    fingerprint: str | None = Field(default=None, max_length=128)
    generatorURL: str | None = Field(default=None, max_length=1024)  # noqa: N815


class AlertmanagerPayload(BaseModel):
    """Alertmanager webhook v4 payload."""

    model_config = ConfigDict(extra="allow")

    version: str | None = Field(default=None, max_length=16)
    groupKey: str | None = Field(default=None, max_length=512)  # noqa: N815
    status: str | None = Field(default=None, max_length=32)
    receiver: str | None = Field(default=None, max_length=128)
    alerts: list[AlertIn] = Field(min_length=1, max_length=100)


class WebhookAcceptedOut(BaseModel):
    accepted: int


class ConfigOut(BaseModel):
    mode: str
    provider: str
    simulated: bool
    version: str
    recovery_cooldown_seconds: int
    max_recovery_attempts: int


class ServiceOut(BaseModel):
    name: str
    container_name: str
    status: str
    healthy: bool
    detail: str
    last_checked: datetime
    simulated: bool
    permanently_broken: bool = False


class ServiceLogsOut(BaseModel):
    service: str
    logs: str
    simulated: bool


class MetricsSummaryOut(BaseModel):
    ts: datetime
    cpu_percent: float | None = None
    memory_percent: float | None = None
    disk_percent: float | None = None
    demo_volume_percent: float | None = None
    services_up: int = 0
    services_total: int = 0
    simulated: bool = False


class MetricsPoint(BaseModel):
    ts: datetime
    cpu_percent: float | None = None
    memory_percent: float | None = None
    disk_percent: float | None = None
    demo_volume_percent: float | None = None


class MetricsSeriesOut(BaseModel):
    minutes: int
    points: list[MetricsPoint]
    simulated: bool


class IncidentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts: datetime
    kind: str
    message: str
    data: dict[str, Any]


class RecoveryActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service: str
    action: str
    attempt_no: int
    started_at: datetime
    finished_at: datetime | None
    success: bool
    verified: bool
    error: str | None
    simulated: bool


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    key: str
    url: str | None
    mock: bool
    summary_provider: str
    summary: str
    created_at: datetime


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fingerprint: str
    alert_name: str
    service: str
    severity: str
    status: str
    summary: str
    source: str
    simulated: bool
    started_at: datetime
    resolved_at: datetime | None
    recovery_seconds: float | None
    attempts: int
    labels: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    ticket: TicketOut | None = None


class IncidentDetailOut(IncidentOut):
    events: list[IncidentEventOut] = Field(default_factory=list)
    actions: list[RecoveryActionOut] = Field(default_factory=list)


class IncidentListOut(BaseModel):
    items: list[IncidentOut]
    total: int
    limit: int
    offset: int


class StatsOut(BaseModel):
    total_incidents: int
    open_incidents: int
    recovered_incidents: int
    escalated_incidents: int
    resolved_incidents: int
    observed_incidents: int
    tickets_created: int
    success_rate: float | None
    mttr_seconds: float | None
    recent_recoveries: list[dict[str, Any]]
    simulated: bool


class DemoActionOut(BaseModel):
    action: str
    target: str
    message: str
    simulated: bool = True


class ChaosToggleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
