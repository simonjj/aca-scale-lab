"""Approximate cost estimation for test executions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from models.entities import DeploymentConfiguration, LoadTestScenario  # type: ignore[import-not-found]

_CONSUMPTION_COST_PER_REPLICA_HOUR = 0.09  # rough estimate in USD
_LOAD_TESTING_COST_PER_VUH = 0.0003  # virtual user hour
_DEDICATED_PROFILE_COST: Dict[str, float] = {
    "D4": 0.45,
    "D8": 0.9,
    "D16": 1.8,
    "D32": 3.6,
    "E4": 0.55,
    "E8": 1.1,
    "E16": 2.2,
    "E32": 4.4,
}


@dataclass
class CostBreakdown:
    compute_hourly: float
    load_test: float
    total_hourly: float
    total_estimated: float
    notes: str


class CostEstimator:
    """Calculate rough cost projections for a given configuration."""

    def estimate(
        self,
        deployment: Optional[DeploymentConfiguration],
        scenario: LoadTestScenario,
    ) -> Optional[CostBreakdown]:
        if not deployment:
            return None

        hours = max(scenario.duration_minutes / 60.0, 0.1)
        replica_baseline = max((deployment.scaling.min_replicas + deployment.scaling.max_replicas) / 2, 1)

        if deployment.compute_type == "dedicated":
            profile = deployment.workload_profile or "D4"
            hourly_rate = _DEDICATED_PROFILE_COST.get(profile.upper(), _DEDICATED_PROFILE_COST["D4"])
            compute_hourly = hourly_rate * replica_baseline
            notes = f"Dedicated profile {profile} assumed at ${hourly_rate:.2f}/hour per active replica."
        else:
            compute_hourly = replica_baseline * _CONSUMPTION_COST_PER_REPLICA_HOUR
            notes = "Consumption pricing estimated from standard ACA rates."

        load_testing_vuh = scenario.virtual_users * hours
        load_testing_cost = load_testing_vuh * _LOAD_TESTING_COST_PER_VUH

        total_hourly = compute_hourly + (load_testing_cost / hours if hours else 0)
        total_estimated = compute_hourly * hours + load_testing_cost

        return CostBreakdown(
            compute_hourly=round(compute_hourly, 4),
            load_test=round(load_testing_cost, 4),
            total_hourly=round(total_hourly, 4),
            total_estimated=round(total_estimated, 4),
            notes=notes,
        )
