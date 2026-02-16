"""REST API routes for the Scale Lab UI."""

from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter, HTTPException

from ..engine import execute_plan, generate_all_configs, get_run, list_runs, run_preflight
from ..models import (
    APP_PROFILE_DEFAULTS,
    INTENSITY_DEFAULTS,
    SCALING_DEFAULTS,
    WP_SPECS,
    PreflightResult,
    RunStatus,
    TestPlanRequest,
)

router = APIRouter()


@router.get("/profiles")
async def get_profiles() -> Dict:
    """Return all available presets and profile metadata for the UI."""
    return {
        "app_profiles": APP_PROFILE_DEFAULTS,
        "workload_profiles": WP_SPECS,
        "intensity_presets": INTENSITY_DEFAULTS,
        "scaling_presets": SCALING_DEFAULTS,
    }


@router.post("/preview")
async def preview_configs(plan: TestPlanRequest) -> List[Dict]:
    """Generate and return YAML configs without executing them."""
    return generate_all_configs(plan)


@router.post("/preflight")
async def preflight(plan: TestPlanRequest) -> PreflightResult:
    """Run pre-flight checks and return results."""
    return await run_preflight(plan)


@router.post("/run")
async def start_run(plan: TestPlanRequest) -> Dict[str, str]:
    """Kick off the scale test plan."""
    run_id = await execute_plan(plan)
    return {"run_id": run_id}


@router.get("/run/{run_id}")
async def get_run_status(run_id: str) -> RunStatus:
    """Get the status of a running or completed test."""
    status = get_run(run_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return status


@router.get("/runs")
async def get_all_runs() -> List[RunStatus]:
    return list_runs()
