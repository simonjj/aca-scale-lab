"""Engine that generates YAML test configs and orchestrates scale-test runs."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from .models import (
    INTENSITY_DEFAULTS,
    SCALING_DEFAULTS,
    WP_SPECS,
    PreflightResult,
    RunStatus,
    TestPlanRequest,
    WorkloadProfile,
)

import logging

_log = logging.getLogger("scale-lab-ui.engine")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")

# In-memory run tracker
_RUNS: Dict[str, RunStatus] = {}


def _slug(value: str) -> str:
    import re
    return re.sub(r"[^a-z0-9-]", "-", value.lower()).strip("-")[:40]


def _resolve_az() -> str:
    """Find az CLI binary."""
    import shutil
    az = shutil.which("az")
    if az:
        return az
    for candidate in ["az", "az.cmd"]:
        if shutil.which(candidate):
            return candidate
    return "az"


# ── Config Generation ─────────────────────────────────────────────────────────

def generate_config(plan: TestPlanRequest, wp: WorkloadProfile) -> Dict[str, Any]:
    """Build a harness-compatible YAML config dict for one workload profile."""
    intensity = INTENSITY_DEFAULTS[plan.intensity.value]
    scaling = SCALING_DEFAULTS[plan.scaling.value]
    wp_spec = WP_SPECS[wp.value]
    env_vars = plan.app_profile.env_dict()
    slug = _slug(f"{plan.name}-{wp.value}")

    duration = plan.duration_minutes or intensity["duration_minutes"]
    vus = plan.virtual_users or intensity["virtual_users"]
    min_r = plan.min_replicas or scaling["min_replicas"]
    max_r = plan.max_replicas or scaling["max_replicas"]

    config: Dict[str, Any] = {
        "version": "v1.0",
        "metadata": {
            "name": slug,
            "description": f"Scale Lab — {wp.value} {plan.intensity.value} ({plan.name})",
        },
        "application": {
            "type": "container_image",
            "container_image": plan.container_image,
            "health_endpoint": "/health",
            "port": 8080,
            "environment": env_vars,
            "secrets": [],
        },
        "deployment": {
            "azure": {
                "resource_group": plan.resource_group,
                "location": plan.location,
            },
            "container_apps": {
                "environment_name": "scale-lab-env",
                "compute_type": wp_spec["compute_type"],
                "resources": {"cpu": "1", "memory": "2Gi"},
                "scaling": {
                    "min_replicas": min_r,
                    "max_replicas": max_r,
                    "rules": [
                        {
                            "name": "http-default",
                            "type": "http",
                            "metadata": {"concurrentRequests": str(scaling["concurrent_requests"])},
                        }
                    ],
                },
            },
        },
        "load_testing": {
            "azure_load_testing": {
                "resource_name": "scale-lab-alt",
                "location": plan.location,
            },
            "scenarios": [
                {
                    "name": "scenario",
                    "type": "stress",
                    "duration_minutes": duration,
                    "virtual_users": vus,
                    "ramp_up_time": intensity["ramp_up_seconds"],
                    "test_script": "baseline",
                    "parameters": {
                        "min_rps": str(intensity["min_rps"]),
                        "max_rps": str(intensity["max_rps"]),
                        "engine_instances": str(intensity["engine_instances"]),
                    },
                    "success_criteria": [
                        {"metric": "response_time", "operator": "less_than", "percentile": 95, "threshold": 2000},
                        {"metric": "error_rate", "operator": "less_than", "threshold": 5.0},
                    ],
                }
            ],
        },
        "monitoring": {
            "application_insights": {"enabled": True},
            "log_analytics": {"retention_days": 90},
        },
        "cleanup": {
            "auto_cleanup": False,
            "preserve_reports": True,
            "retention_hours": 24,
        },
    }

    # Add workload profile details for dedicated
    if wp_spec["compute_type"] == "dedicated":
        ca = config["deployment"]["container_apps"]
        ca["workload_profile"] = wp.value
        ca["workload_profile_min_nodes"] = 3
        ca["workload_profile_max_nodes"] = 10

    return config


def generate_all_configs(plan: TestPlanRequest) -> List[Dict[str, Any]]:
    return [generate_config(plan, wp) for wp in plan.workload_profiles]


# ── Pre-Flight ────────────────────────────────────────────────────────────────

async def run_preflight(plan: TestPlanRequest) -> PreflightResult:
    checks: List[Dict[str, object]] = []

    # 1. Azure Identity — try DefaultAzureCredential (Managed Identity on ACA, CLI locally)
    try:
        from azure.identity import DefaultAzureCredential
        cred = DefaultAzureCredential()
        token = cred.get_token("https://management.azure.com/.default")
        if token:
            checks.append({"name": "Azure Identity", "ok": True, "detail": "Authenticated via Managed Identity / DefaultAzureCredential"})
        else:
            checks.append({"name": "Azure Identity", "ok": False, "detail": "Could not acquire token"})
    except ImportError:
        # Fallback: check az CLI
        try:
            proc = await asyncio.create_subprocess_exec(
                _resolve_az(), "account", "show", "--output", "json",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await proc.communicate()
            if proc.returncode == 0:
                acct = json.loads(stdout.decode())
                checks.append({"name": "Azure Identity", "ok": True, "detail": f"CLI auth: {acct.get('name', '?')}"})
            else:
                checks.append({"name": "Azure Identity", "ok": False, "detail": "No credential available"})
        except Exception:
            checks.append({"name": "Azure Identity", "ok": False, "detail": "No Azure credential found"})
    except Exception as exc:
        # DefaultAzureCredential failed — try CLI fallback
        try:
            proc = await asyncio.create_subprocess_exec(
                _resolve_az(), "account", "show", "--output", "json",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await proc.communicate()
            if proc.returncode == 0:
                acct = json.loads(stdout.decode())
                checks.append({"name": "Azure Identity", "ok": True, "detail": f"CLI auth: {acct.get('name', '?')}"})
            else:
                checks.append({"name": "Azure Identity", "ok": False, "detail": f"No credential: {exc}"})
        except Exception:
            checks.append({"name": "Azure Identity", "ok": False, "detail": f"No credential: {exc}"})

    # 2. Azure CLI available (informational — not required if Managed Identity works)
    try:
        proc = await asyncio.create_subprocess_exec(
            _resolve_az(), "version", "--output", "json",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            version_info = json.loads(stdout.decode())
            checks.append({"name": "Azure CLI", "ok": True, "detail": f"v{version_info.get('azure-cli', '?')}"})
        else:
            checks.append({"name": "Azure CLI", "ok": True, "detail": "Not found (using Managed Identity)"})
    except Exception:
        checks.append({"name": "Azure CLI", "ok": True, "detail": "Not found (using Managed Identity)"})

    # 3. ALT extension (only matters if CLI is present)
    try:
        proc = await asyncio.create_subprocess_exec(
            _resolve_az(), "extension", "list", "--output", "json",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        exts = json.loads(stdout.decode()) if proc.returncode == 0 else []
        has_alt = any(e.get("name") == "load" for e in exts)
        if has_alt:
            checks.append({"name": "ALT Extension", "ok": True, "detail": "az load extension installed"})
        else:
            checks.append({"name": "ALT Extension", "ok": True, "detail": "Will install on first run if needed"})
    except Exception:
        checks.append({"name": "ALT Extension", "ok": True, "detail": "Will install on first run if needed"})

    # 4. Resource group access
    try:
        proc = await asyncio.create_subprocess_exec(
            _resolve_az(), "group", "show", "--name", plan.resource_group, "--output", "json",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        _, _ = await proc.communicate()
        if proc.returncode == 0:
            checks.append({"name": "Resource Group", "ok": True, "detail": f"{plan.resource_group} exists"})
        else:
            checks.append({"name": "Resource Group", "ok": True, "detail": f"{plan.resource_group} will be created"})
    except Exception:
        checks.append({"name": "Resource Group", "ok": True, "detail": "Will attempt to create"})

    # 5. Validate config generation
    try:
        configs = generate_all_configs(plan)
        checks.append({
            "name": "Config Generation",
            "ok": True,
            "detail": f"{len(configs)} config(s) for {', '.join(wp.value for wp in plan.workload_profiles)}",
        })
    except Exception as exc:
        checks.append({"name": "Config Generation", "ok": False, "detail": str(exc)})

    all_ok = all(c.get("ok") for c in checks)
    return PreflightResult(ok=all_ok, checks=checks)


# ── Run Orchestration ─────────────────────────────────────────────────────────

def get_run(run_id: str) -> Optional[RunStatus]:
    return _RUNS.get(run_id)


def list_runs() -> List[RunStatus]:
    return list(_RUNS.values())


async def execute_plan(plan: TestPlanRequest) -> str:
    """Kick off the test plan in the background. Returns run_id."""
    run_id = f"run-{uuid.uuid4().hex[:8]}"
    status = RunStatus(
        run_id=run_id,
        status="pending",
        profiles_total=len(plan.workload_profiles),
        message="Initialising…",
    )
    _RUNS[run_id] = status
    asyncio.create_task(_run_all(run_id, plan))
    return run_id


async def _run_all(run_id: str, plan: TestPlanRequest) -> None:
    status = _RUNS[run_id]
    results: List[Dict] = []
    _log.info(f"[{run_id}] Starting run with {len(plan.workload_profiles)} profiles")

    try:
        for i, wp in enumerate(plan.workload_profiles):
            status.status = "deploying"
            status.current_profile = wp.value
            status.profiles_done = i

            config = generate_config(plan, wp)
            slug = _slug(f"{plan.name}-{wp.value}")

            # Populate expected deployment URLs immediately
            sub_id = "30501c6c-81f6-41ac-a388-d29cf43a020d"
            rg = plan.resource_group
            env_name = "scale-lab-env"
            alt_name = "scale-lab-alt"
            portal_rg = f"https://portal.azure.com/#@/resource/subscriptions/{sub_id}/resourceGroups/{rg}/overview"
            portal_alt = f"https://portal.azure.com/#@/resource/subscriptions/{sub_id}/resourceGroups/{rg}/providers/Microsoft.LoadTestService/loadTests/{alt_name}/overview"
            status.deployment_urls[wp.value] = {
                "app_name": slug,
                "environment": env_name,
                "resource_group": rg,
                "alt_resource": alt_name,
                "portal_rg_url": portal_rg,
                "portal_alt_url": portal_alt,
                "app_url": "pending…",
            }
            status.message = f"Deploying {wp.value} environment…"
            _log.info(f"[{run_id}] Profile {i+1}/{len(plan.workload_profiles)}: {wp.value}")

            config_yaml = yaml.dump(config, default_flow_style=False)

            # Write temp config
            tmp_dir = Path("artifacts/ui-runs") / run_id
            tmp_dir.mkdir(parents=True, exist_ok=True)
            cfg_path = tmp_dir / f"{_slug(wp.value)}.yaml"
            cfg_path.write_text(config_yaml, encoding="utf-8")
            _log.info(f"[{run_id}] Config written to {cfg_path}")

            # Execute via the existing CLI harness (streams output for live status updates)
            result = await _run_single(cfg_path, tmp_dir, wp.value, run_status=status)

            # Extract the actual app URL and ALT portal URL from the result report
            report = result.get("report", {})
            dep = report.get("deployment", {}) if isinstance(report, dict) else {}
            app_url = dep.get("url", "")
            if app_url and not app_url.startswith("http"):
                app_url = f"https://{app_url}"
            if app_url:
                status.deployment_urls[wp.value]["app_url"] = app_url

            # Extract ALT test run portal URL
            execution = report.get("execution", {}) if isinstance(report, dict) else {}
            details = execution.get("details", {}) if isinstance(execution, dict) else {}
            cmd_payload = details.get("command_payload", {}) if isinstance(details, dict) else {}
            portal_url = cmd_payload.get("portalUrl", "") if isinstance(cmd_payload, dict) else ""
            if portal_url:
                status.deployment_urls[wp.value]["alt_run_url"] = portal_url

            _log.info(f"[{run_id}] Profile {wp.value} finished: exit_code={result.get('exit_code')}, output_len={len(result.get('output', ''))}")
            results.append(result)

        status.status = "done"
        status.profiles_done = len(plan.workload_profiles)
        status.message = "All profiles completed"
        status.results = results
        _log.info(f"[{run_id}] Run completed successfully")

    except Exception as exc:
        _log.error(f"[{run_id}] Run failed with exception: {exc}", exc_info=True)
        status.status = "failed"
        status.message = str(exc)
        status.results = results


async def _run_single(config_path: Path, artifacts_dir: Path, wp_name: str,
                     run_status: Optional[RunStatus] = None) -> Dict:
    """Run the CLI harness for a single config, returning summary.
    
    If run_status is provided, updates it in real-time as the subprocess streams output
    (e.g. setting status to 'testing' when ALT starts, extracting portal URLs).
    """
    # In the container, harness root is /app and src/ is at /app/src
    harness_root = Path("/app")
    src_dir = harness_root / "src"

    # Fall back to relative path if /app/src doesn't exist (local dev)
    if not src_dir.exists():
        harness_root = Path(__file__).resolve().parent.parent.parent
        src_dir = harness_root / "src"

    _log.info(f"[{wp_name}] harness_root={harness_root}, src_dir={src_dir}, exists={src_dir.exists()}")
    _log.info(f"[{wp_name}] config_path={config_path}")

    cmd = [
        "python", "-u", "-m", "cli",
        "--config", str(config_path),
        "run",
        "--artifacts-dir", str(artifacts_dir),
        "--skip-cleanup",
    ]
    _log.info(f"[{wp_name}] Running command: {' '.join(cmd)}")

    env_addition = {"PYTHONPATH": str(src_dir)}

    import os
    env = {**os.environ, **env_addition}

    collected_lines: List[str] = []

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
            cwd=str(harness_root),
        )

        # Stream output line-by-line to detect phase transitions and URLs
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            decoded = line.decode(errors="replace").rstrip()
            collected_lines.append(decoded)
            _log.info(f"[{wp_name}] >> {decoded}")

            if run_status:
                # Detect phase: deploying → testing → collecting
                if "Executing load test" in decoded or "test-run create" in decoded.lower():
                    run_status.status = "testing"
                    run_status.message = f"Running load test on {wp_name}…"
                elif "Collecting metrics" in decoded or "generating report" in decoded.lower():
                    run_status.status = "collecting"
                    run_status.message = f"Collecting metrics for {wp_name}…"

                # Extract ALT portal URL from log output (harness logs the full az command output)
                if "portalUrl" in decoded or "portal.azure.com" in decoded:
                    import re
                    url_match = re.search(r'(https://portal\.azure\.com/[^\s"]+)', decoded)
                    if url_match and wp_name in (run_status.deployment_urls or {}):
                        run_status.deployment_urls[wp_name]["alt_run_url"] = url_match.group(1)

                # Detect health check success → app is live
                if "Health check succeeded" in decoded:
                    import re
                    url_match = re.search(r'https?://\S+', decoded)
                    if url_match and wp_name in (run_status.deployment_urls or {}):
                        run_status.deployment_urls[wp_name]["app_url"] = url_match.group(0)

        await proc.wait()
        output = "\n".join(collected_lines)
        _log.info(f"[{wp_name}] Process exited with code {proc.returncode}")
        if proc.returncode != 0:
            _log.error(f"[{wp_name}] Last 1000 chars: {output[-1000:]}")

        # Try to find the execution JSON
        exec_dir = artifacts_dir / "executions"
        report_data = {}
        if exec_dir.exists():
            for f in sorted(exec_dir.glob("*.json")):
                report_data = json.loads(f.read_text(encoding="utf-8"))

        return {
            "profile": wp_name,
            "exit_code": proc.returncode,
            "output": output[-2000:],  # last 2k chars
            "report": report_data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        _log.error(f"[{wp_name}] Exception running subprocess: {exc}", exc_info=True)
        return {
            "profile": wp_name,
            "exit_code": -1,
            "output": str(exc),
            "report": {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
