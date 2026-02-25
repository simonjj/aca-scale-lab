"""Pydantic models for the Scale Lab UI."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


# ── Simulation App Profiles ──────────────────────────────────────────────────

class AppProfilePreset(str, Enum):
    FAST = "fast"
    SLOW = "slow"
    BASELINE = "baseline"
    ADVANCED = "advanced"


APP_PROFILE_DEFAULTS: Dict[str, Dict[str, str]] = {
    "fast": {
        "RESPONSE_DELAY_MS": "0",
        "DELAY_VARIANCE_MS": "0",
        "CPU_BURN_MS": "0",
        "ERROR_RATE": "0.0",
        "RESPONSE_SIZE_BYTES": "64",
        "WORKERS": "4",
    },
    "slow": {
        "RESPONSE_DELAY_MS": "200",
        "DELAY_VARIANCE_MS": "100",
        "CPU_BURN_MS": "50",
        "ERROR_RATE": "0.01",
        "RESPONSE_SIZE_BYTES": "2048",
        "WORKERS": "2",
    },
    "baseline": {
        "RESPONSE_DELAY_MS": "15",
        "DELAY_VARIANCE_MS": "10",
        "CPU_BURN_MS": "2",
        "ERROR_RATE": "0.005",
        "RESPONSE_SIZE_BYTES": "512",
        "WORKERS": "4",
    },
}


class SimAppConfig(BaseModel):
    preset: AppProfilePreset = AppProfilePreset.BASELINE
    RESPONSE_DELAY_MS: str = "15"
    DELAY_VARIANCE_MS: str = "10"
    CPU_BURN_MS: str = "2"
    ERROR_RATE: str = "0.005"
    RESPONSE_SIZE_BYTES: str = "512"
    WORKERS: str = "4"

    def env_dict(self) -> Dict[str, str]:
        if self.preset != AppProfilePreset.ADVANCED:
            return dict(APP_PROFILE_DEFAULTS[self.preset.value])
        return {
            "RESPONSE_DELAY_MS": self.RESPONSE_DELAY_MS,
            "DELAY_VARIANCE_MS": self.DELAY_VARIANCE_MS,
            "CPU_BURN_MS": self.CPU_BURN_MS,
            "ERROR_RATE": self.ERROR_RATE,
            "RESPONSE_SIZE_BYTES": self.RESPONSE_SIZE_BYTES,
            "WORKERS": self.WORKERS,
        }


# ── Workload Profiles ────────────────────────────────────────────────────────

class WorkloadProfile(str, Enum):
    CONSUMPTION = "Consumption"
    D4 = "D4"
    D8 = "D8"
    D16 = "D16"
    D32 = "D32"
    E4 = "E4"
    E8 = "E8"
    E16 = "E16"
    E32 = "E32"


WP_SPECS: Dict[str, Dict[str, str]] = {
    "Consumption": {"compute_type": "consumption", "cpu": "1", "memory": "2Gi", "description": "Shared multi-tenant, pay-per-use"},
    "D4": {"compute_type": "dedicated", "cpu": "4", "memory": "16Gi", "description": "General-purpose dedicated, 4 vCPU / 16 GiB"},
    "D8": {"compute_type": "dedicated", "cpu": "8", "memory": "32Gi", "description": "General-purpose dedicated, 8 vCPU / 32 GiB"},
    "D16": {"compute_type": "dedicated", "cpu": "16", "memory": "64Gi", "description": "General-purpose dedicated, 16 vCPU / 64 GiB"},
    "D32": {"compute_type": "dedicated", "cpu": "32", "memory": "128Gi", "description": "General-purpose dedicated, 32 vCPU / 128 GiB"},
    "E4": {"compute_type": "dedicated", "cpu": "4", "memory": "32Gi", "description": "Memory-optimised, 4 vCPU / 32 GiB"},
    "E8": {"compute_type": "dedicated", "cpu": "8", "memory": "64Gi", "description": "Memory-optimised, 8 vCPU / 64 GiB"},
    "E16": {"compute_type": "dedicated", "cpu": "16", "memory": "128Gi", "description": "Memory-optimised, 16 vCPU / 128 GiB"},
    "E32": {"compute_type": "dedicated", "cpu": "32", "memory": "256Gi", "description": "Memory-optimised, 32 vCPU / 256 GiB"},
}


# ── Load Test Intensity ──────────────────────────────────────────────────────

class IntensityPreset(str, Enum):
    SMOKE = "smoke"
    MODERATE = "moderate"
    STRESS = "stress"
    EXTREME = "extreme"


INTENSITY_DEFAULTS: Dict[str, Dict[str, object]] = {
    "smoke": {
        "label": "Smoke Test",
        "description": "Quick sanity check — 5 min, 100 VUs, gentle ramp",
        "duration_minutes": 5,
        "virtual_users": 100,
        "ramp_up_seconds": 30,
        "min_rps": "100",
        "max_rps": "1000",
        "engine_instances": "1",
    },
    "moderate": {
        "label": "Moderate Load",
        "description": "Steady state — 15 min, 1,000 VUs, sustained",
        "duration_minutes": 15,
        "virtual_users": 1000,
        "ramp_up_seconds": 120,
        "min_rps": "500",
        "max_rps": "10000",
        "engine_instances": "2",
    },
    "stress": {
        "label": "Stress Test",
        "description": "Push limits — 30 min, 3,000 VUs, aggressive ramp",
        "duration_minutes": 30,
        "virtual_users": 3000,
        "ramp_up_seconds": 300,
        "min_rps": "2000",
        "max_rps": "30000",
        "engine_instances": "5",
    },
    "extreme": {
        "label": "Extreme Burst",
        "description": "Full blast — 40 min, 5,000 VUs, max engines",
        "duration_minutes": 40,
        "virtual_users": 5000,
        "ramp_up_seconds": 600,
        "min_rps": "5000",
        "max_rps": "100000",
        "engine_instances": "10",
    },
}


# ── Scaling Config ────────────────────────────────────────────────────────────

class ScalingPreset(str, Enum):
    DEFAULT = "default"
    AGGRESSIVE = "aggressive"
    CONSERVATIVE = "conservative"


SCALING_DEFAULTS: Dict[str, Dict[str, object]] = {
    "default": {
        "label": "Balanced",
        "min_replicas": 10,
        "max_replicas": 50,
        "concurrent_requests": 10,
    },
    "aggressive": {
        "label": "Aggressive",
        "min_replicas": 5,
        "max_replicas": 100,
        "concurrent_requests": 2,
    },
    "conservative": {
        "label": "Conservative",
        "min_replicas": 5,
        "max_replicas": 100,
        "concurrent_requests": 50,
    },
}


# ── Full Test Plan ────────────────────────────────────────────────────────────

class TestPlanRequest(BaseModel):
    """User-submitted test plan from the UI."""
    name: str = Field(default="scale-test", min_length=3, max_length=50)
    app_profile: SimAppConfig = Field(default_factory=SimAppConfig)
    workload_profiles: List[WorkloadProfile] = Field(default=[WorkloadProfile.CONSUMPTION])
    intensity: IntensityPreset = IntensityPreset.MODERATE
    scaling: ScalingPreset = ScalingPreset.DEFAULT
    resource_group: str = Field(default=None)
    location: str = Field(default=None)
    container_image: str = Field(default="simon.azurecr.io/simulation-app:latest")

    # Advanced overrides (optional)
    duration_minutes: Optional[int] = None
    virtual_users: Optional[int] = None
    min_replicas: Optional[int] = None
    max_replicas: Optional[int] = None

    def model_post_init(self, __context) -> None:
        import os
        if self.resource_group is None:
            self.resource_group = os.environ.get("AZURE_RESOURCE_GROUP", "rg-scale-lab-ui")
        if self.location is None:
            self.location = os.environ.get("AZURE_LOCATION", "swedencentral")


class PreflightResult(BaseModel):
    ok: bool
    checks: List[Dict[str, object]]


class RunStatus(BaseModel):
    run_id: str
    status: str  # pending | deploying | testing | collecting | done | failed
    current_profile: Optional[str] = None
    profiles_total: int = 0
    profiles_done: int = 0
    message: str = ""
    deployment_urls: Dict[str, Dict[str, str]] = {}  # profile -> {app_url, portal_url, alt_url}
    results: Optional[List[Dict]] = None
