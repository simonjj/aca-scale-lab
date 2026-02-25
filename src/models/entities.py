"""Domain models representing harness configurations."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ScalingRule:
    name: str
    rule_type: str
    metadata: Dict[str, str]


@dataclass
class ScalingConfiguration:
    min_replicas: int = 1
    max_replicas: int = 10
    rules: List[ScalingRule] = field(default_factory=list)
    cpu_limit: Optional[str] = None
    memory_limit: Optional[str] = None


@dataclass
class ResourceAllocation:
    cpu: Optional[str] = None
    memory: Optional[str] = None


@dataclass
class ApplicationConfiguration:
    app_type: str
    container_image: Optional[str] = None
    external_url: Optional[str] = None
    health_endpoint: str = "/health"
    port: int = 80
    environment_variables: Dict[str, str] = field(default_factory=dict)
    secrets: Dict[str, str] = field(default_factory=dict)


@dataclass
class WorkloadProfileSpec:
    name: str
    workload_profile_type: str
    min_nodes: int = 3
    max_nodes: int = 10


@dataclass
class DeploymentConfiguration:
    compute_type: str
    resource_group: str
    location: str
    container_env_name: str
    scaling: ScalingConfiguration = field(default_factory=ScalingConfiguration)
    workload_profile: Optional[str] = None
    workload_profile_min_nodes: int = 3
    workload_profile_max_nodes: int = 10
    all_workload_profiles: List[WorkloadProfileSpec] = field(default_factory=list)
    subscription_id: Optional[str] = None
    resources: ResourceAllocation = field(default_factory=ResourceAllocation)
    use_existing_environment: bool = False


@dataclass
class SuccessCriterion:
    metric: str
    operator: str
    threshold: float
    percentile: Optional[int] = None


@dataclass
class LoadTestScenario:
    name: str
    scenario_type: str
    duration_minutes: int
    virtual_users: int
    ramp_up_time: int = 30
    test_script: Optional[Path] = None
    parameters: Dict[str, str] = field(default_factory=dict)
    success_criteria: List[SuccessCriterion] = field(default_factory=list)


@dataclass
class LoadTestingConfiguration:
    resource_name: str
    location: str
    provision: bool = True  # False when ALT already exists (e.g. AZD deployment)


@dataclass
class CleanupConfiguration:
    auto_cleanup: bool = True
    retention_hours: int = 2
    preserve_reports: bool = True


@dataclass
class TestConfiguration:
    name: str
    description: Optional[str]
    application: ApplicationConfiguration
    deployment: Optional[DeploymentConfiguration]
    scenarios: List[LoadTestScenario]
    load_testing_resource: Optional[LoadTestingConfiguration] = None
    cleanup: CleanupConfiguration = field(default_factory=CleanupConfiguration)
    metadata: Dict[str, str] = field(default_factory=dict)


@dataclass
class TestExecution:
    test_id: str
    execution_id: str
    status: str
    deployment_status: Optional[str] = None
    load_test_status: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TestReport:
    report_id: str
    execution_id: str
    summary: Dict[str, str]
    metrics: Dict[str, float]
    recommendations: List[str] = field(default_factory=list)


def parse_test_configuration(payload: Dict[str, Any]) -> TestConfiguration:
    """Create a TestConfiguration instance from a raw dictionary."""

    metadata = payload.get("metadata", {})
    app_cfg = payload.get("application", {})
    app_config = ApplicationConfiguration(
        app_type=app_cfg.get("type", "container_image"),
        container_image=app_cfg.get("container_image"),
        external_url=app_cfg.get("external_url"),
        health_endpoint=app_cfg.get("health_endpoint", "/health"),
        port=int(app_cfg.get("port", 80)),
        environment_variables=app_cfg.get("environment", {}),
        secrets={item.get("name"): item.get("key_vault_ref") for item in app_cfg.get("secrets", [])},
    )

    deployment_cfg: Optional[DeploymentConfiguration] = None
    deployment_root = payload.get("deployment", {})
    azure_section = deployment_root.get("azure", {})
    deployment_section = deployment_root.get("container_apps")
    if deployment_section:
        scaling_section = deployment_section.get("scaling", {})
        rule_items = scaling_section.get("rules", [])
        rules = [
            ScalingRule(
                name=item.get("name", "default"),
                rule_type=item.get("type", "http"),
                metadata=item.get("metadata", {}),
            )
            for item in rule_items
        ]
        resources_section = deployment_section.get("resources", {})
        scaling = ScalingConfiguration(
            min_replicas=int(scaling_section.get("min_replicas", 1)),
            max_replicas=int(scaling_section.get("max_replicas", 10)),
            rules=rules,
            cpu_limit=resources_section.get("cpu"),
            memory_limit=resources_section.get("memory"),
        )
        all_wp_items = deployment_section.get("all_workload_profiles", [])
        all_wps = [
            WorkloadProfileSpec(
                name=item.get("name", ""),
                workload_profile_type=item.get("workload_profile_type", item.get("name", "")),
                min_nodes=int(item.get("min_nodes", 3)),
                max_nodes=int(item.get("max_nodes", 10)),
            )
            for item in all_wp_items
        ]
        deployment_cfg = DeploymentConfiguration(
            compute_type=deployment_section.get("compute_type", "consumption"),
            resource_group=azure_section.get("resource_group", ""),
            location=azure_section.get("location", ""),
            container_env_name=deployment_section.get("environment_name", ""),
            scaling=scaling,
            workload_profile=deployment_section.get("workload_profile"),
            workload_profile_min_nodes=deployment_section.get("workload_profile_min_nodes", 3),
            workload_profile_max_nodes=deployment_section.get("workload_profile_max_nodes", 10),
            all_workload_profiles=all_wps,
            subscription_id=azure_section.get("subscription_id"),
            resources=ResourceAllocation(
                cpu=resources_section.get("cpu"),
                memory=resources_section.get("memory"),
            ),
            use_existing_environment=deployment_section.get("use_existing_environment", False),
        )
    elif azure_section:
        # Minimal deployment config when only azure section is present (for external URL testing)
        deployment_cfg = DeploymentConfiguration(
            compute_type="consumption",
            resource_group=azure_section.get("resource_group", ""),
            location=azure_section.get("location", ""),
            container_env_name="",
            subscription_id=azure_section.get("subscription_id"),
        )

    load_testing_section = payload.get("load_testing", {})
    scenario_items = load_testing_section.get("scenarios", [])
    scenarios: List[LoadTestScenario] = []
    for item in scenario_items:
        script_ref = item.get("test_script")
        if script_ref and not script_ref.endswith(".jmx"):
            script_ref = f"{script_ref}.jmx"
        script_path = Path("load-tests/scenarios") / script_ref if script_ref else None
        success_items = item.get("success_criteria", [])
        scenarios.append(
            LoadTestScenario(
                name=item.get("name", "baseline"),
                scenario_type=item.get("type", "baseline"),
                duration_minutes=int(item.get("duration_minutes", 5)),
                virtual_users=int(item.get("virtual_users", 50)),
                ramp_up_time=int(item.get("ramp_up_time", 30)),
                test_script=script_path,
                parameters=item.get("parameters", {}),
                success_criteria=[
                    SuccessCriterion(
                        metric=sc.get("metric", "response_time"),
                        operator=sc.get("operator", "less_than"),
                        threshold=float(sc.get("threshold", 0)),
                        percentile=sc.get("percentile"),
                    )
                    for sc in success_items
                ],
            )
        )

    load_testing_resource = None
    alt_section = load_testing_section.get("azure_load_testing", {})
    if alt_section:
        load_testing_resource = LoadTestingConfiguration(
            resource_name=alt_section.get("resource_name", ""),
            location=alt_section.get("location", deployment_root.get("azure", {}).get("location", "")),
            provision=alt_section.get("provision", True),
        )

    cleanup_section = payload.get("cleanup", {})
    cleanup_cfg = CleanupConfiguration(
        auto_cleanup=cleanup_section.get("auto_cleanup", True),
        retention_hours=int(cleanup_section.get("retention_hours", 2)),
        preserve_reports=cleanup_section.get("preserve_reports", True),
    )

    return TestConfiguration(
        name=metadata.get("name", "test"),
        description=metadata.get("description"),
        application=app_config,
        deployment=deployment_cfg,
        scenarios=scenarios,
        load_testing_resource=load_testing_resource,
        cleanup=cleanup_cfg,
        metadata=metadata,
    )
