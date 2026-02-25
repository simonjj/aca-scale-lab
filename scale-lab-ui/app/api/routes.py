"""REST API routes for the Scale Lab UI."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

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


@router.get("/report/{run_id}/{profile}")
async def get_report(run_id: str, profile: str):
    """Serve the generated HTML report for a completed test profile."""
    status = get_run(run_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if not status.results:
        raise HTTPException(status_code=404, detail="No results yet")

    for result in status.results:
        if result.get("profile", "").lower() == profile.lower():
            report_path = result.get("report", {}).get("report", {}).get("path", "")
            if report_path and Path(report_path).exists():
                return HTMLResponse(Path(report_path).read_text(encoding="utf-8"))
            break

    raise HTTPException(status_code=404, detail=f"Report not found for profile '{profile}'")
