"""Utilities for translating scaling configuration into deployment parameters."""

from __future__ import annotations

from typing import Any, Dict, List

from models.entities import DeploymentConfiguration, ScalingRule  # type: ignore[import-not-found]


def _serialize_rules(rules: List[ScalingRule]) -> List[Dict[str, Any]]:
    serialized: List[Dict[str, Any]] = []
    for rule in rules:
        serialized.append(
            {
                "name": rule.name,
                "type": rule.rule_type,
                "metadata": rule.metadata,
            }
        )
    return serialized


def build_parameters(config: DeploymentConfiguration) -> Dict[str, Any]:
    """Build a dictionary of scaling parameters for Bicep templates."""

    scaling = config.scaling
    params: Dict[str, Any] = {
        "minReplicas": scaling.min_replicas,
        "maxReplicas": scaling.max_replicas,
        "scaleRules": _serialize_rules(scaling.rules),
        "containerCpu": scaling.cpu_limit or config.resources.cpu or "0.5",
        "containerMemory": scaling.memory_limit or config.resources.memory or "1Gi",
    }
    if config.workload_profile:
        params["workloadProfile"] = config.workload_profile
        params["workloadProfileMinNodes"] = config.workload_profile_min_nodes
        params["workloadProfileMaxNodes"] = config.workload_profile_max_nodes
    return params
