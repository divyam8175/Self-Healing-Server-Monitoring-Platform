"""Public rate-limited simulation endpoints (active ONLY with SimulationProvider)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_provider
from app.core.errors import NotFoundError
from app.core.ratelimit import enforce_demo_rate_limit
from app.providers.base import RemediationProvider
from app.providers.simulation_provider import SimulationProvider
from app.schemas.api import DemoActionOut

router = APIRouter(
    prefix="/demo",
    tags=["demo"],
    dependencies=[Depends(enforce_demo_rate_limit)],
)


def _require_sim(provider: RemediationProvider) -> SimulationProvider:
    if not isinstance(provider, SimulationProvider):
        raise NotFoundError("Demo endpoints are only available in simulation/demo mode.")
    return provider


@router.post("/services/{name}/break", response_model=DemoActionOut)
def break_service(
    name: str, provider: RemediationProvider = Depends(get_provider)
) -> DemoActionOut:
    sim = _require_sim(provider)
    sim.break_service(name)
    return DemoActionOut(
        action="break",
        target=name,
        message=(
            f"[SIM] Service '{name}' marked crashed. Remediation engine will detect and recover it."
        ),
    )


@router.post("/services/{name}/break-permanently", response_model=DemoActionOut)
def break_service_permanently(
    name: str, provider: RemediationProvider = Depends(get_provider)
) -> DemoActionOut:
    sim = _require_sim(provider)
    sim.break_permanently(name)
    return DemoActionOut(
        action="break_permanently",
        target=name,
        message=(
            f"[SIM] Persistent fault injected on '{name}'. "
            "Retries will fail and escalate to a ticket."
        ),
    )


@router.post("/disk/fill", response_model=DemoActionOut)
def fill_disk(provider: RemediationProvider = Depends(get_provider)) -> DemoActionOut:
    sim = _require_sim(provider)
    ratio = sim.fill_disk()
    return DemoActionOut(
        action="fill_disk",
        target="demo-volume",
        message=f"[SIM] Demo volume usage spiked to {round(ratio * 100, 1)}%.",
    )


@router.post("/reset", response_model=DemoActionOut)
def reset_demo(provider: RemediationProvider = Depends(get_provider)) -> DemoActionOut:
    sim = _require_sim(provider)
    sim.reset()
    return DemoActionOut(
        action="reset",
        target="all",
        message="[SIM] All simulated services and demo volume reset to healthy state.",
    )
