"""Metrics summary, time series, and platform statistics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.deps import get_db, get_provider
from app.providers.base import RemediationProvider
from app.schemas.api import MetricsSeriesOut, MetricsSummaryOut, StatsOut
from app.services.incident_service import compute_stats

router = APIRouter(tags=["metrics"])


@router.get("/metrics/summary", response_model=MetricsSummaryOut)
def metrics_summary(
    provider: RemediationProvider = Depends(get_provider),
) -> MetricsSummaryOut:
    return provider.metrics_summary()


@router.get("/metrics/series", response_model=MetricsSeriesOut)
def metrics_series(
    minutes: int = Query(default=30, ge=1, le=180),
    provider: RemediationProvider = Depends(get_provider),
) -> MetricsSeriesOut:
    return provider.metrics_series(minutes=minutes)


@router.get("/stats", response_model=StatsOut)
def stats(
    db: Session = Depends(get_db),
    provider: RemediationProvider = Depends(get_provider),
) -> StatsOut:
    return StatsOut(**compute_stats(db, simulated=provider.simulated))
