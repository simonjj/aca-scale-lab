"""CLI command to execute the end-to-end test workflow."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

import click  # type: ignore[import-not-found]

from models.entities import LoadTestScenario, TestConfiguration, TestReport, parse_test_configuration  # type: ignore[import-not-found]
from models.exceptions import AzureOperationError, HarnessError  # type: ignore[import-not-found]
from orchestrator.analyzer.metrics_collector import MetricsCollector  # type: ignore[import-not-found]
from orchestrator.analyzer.report_generator import ReportGenerator  # type: ignore[import-not-found]
from orchestrator.cleanup.cleanup_manager import CleanupManager  # type: ignore[import-not-found]
from orchestrator.deployer.container_apps import ContainerAppsDeployer  # type: ignore[import-not-found]
from orchestrator.deployer.health_checker import HealthChecker  # type: ignore[import-not-found]
from orchestrator.tester.load_test_client import LoadTestClient  # type: ignore[import-not-found]
from services.azure_auth import AzureAuthenticator  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]
from .. import CLIContext

_LOG = get_logger("cli.run")


def _resolve_config(ctx: CLIContext) -> TestConfiguration:
    if ctx.config is not None:
        data = ctx.config
    elif ctx.config_path is not None:
        data = ctx.loader.load(ctx.config_path)
    else:
        raise click.ClickException("Configuration is required. Provide --config or run 'init'.")

    return parse_test_configuration(data)


def _select_scenario(config: TestConfiguration, name: Optional[str]) -> LoadTestScenario:
    if not config.scenarios:
        raise click.ClickException("Configuration does not define any load test scenarios.")

    if name is None:
        return config.scenarios[0]

    for scenario in config.scenarios:
        if scenario.name == name:
            return scenario

    raise click.ClickException(f"Scenario '{name}' was not found in configuration.")


@click.command(name="run")
@click.option(
    "--config",
    "config_path",
    type=click.Path(path_type=Path),
    help="Path to harness configuration file.",
)
@click.option(
    "--scenario",
    type=str,
    help="Name of the load test scenario to execute (defaults to first scenario).",
)
@click.option(
    "--artifacts-dir",
    type=click.Path(path_type=Path),
    default=Path("artifacts"),
    show_default=True,
    help="Directory for execution metadata and reports.",
)
@click.option(
    "--skip-deploy",
    is_flag=True,
    help="Skip infrastructure deployment (assumes target app already provisioned).",
)
@click.option(
    "--skip-cleanup",
    is_flag=True,
    help="Retain resources after execution for debugging.",
)
@click.option(
    "--skip-health-check",
    is_flag=True,
    help="Skip application health check (useful for scale-from-zero tests).",
)
@click.pass_obj
def run_command(
    ctx: CLIContext,
    config_path: Optional[Path],
    scenario: Optional[str],
    artifacts_dir: Path,
    skip_deploy: bool,
    skip_cleanup: bool,
    skip_health_check: bool,
) -> None:
    """Execute deployment, load testing, metrics collection, and reporting."""

    ctx.apply_config(config_path)
    test_config = _resolve_config(ctx)
    selected_scenario = _select_scenario(test_config, scenario)

    authenticator = AzureAuthenticator()
    try:
        credential = authenticator.get_credential()
        azure_context = authenticator.get_context()
    except RuntimeError as exc:  # pragma: no cover - requires Azure CLI
        raise click.ClickException(str(exc)) from exc

    artifacts_root = artifacts_dir if artifacts_dir.is_absolute() else Path.cwd() / artifacts_dir
    reports_dir = artifacts_root / "reports"
    executions_dir = artifacts_root / "executions"
    reports_dir.mkdir(parents=True, exist_ok=True)
    executions_dir.mkdir(parents=True, exist_ok=True)

    deployer = ContainerAppsDeployer(credential, azure_context)
    health_checker = HealthChecker()
    load_test_client = LoadTestClient(credential, azure_context)
    metrics_collector = MetricsCollector(credential, azure_context)
    report_generator = ReportGenerator()
    cleanup_manager = CleanupManager(credential, azure_context)

    deployment_result = None
    if not skip_deploy:
        _LOG.info("Starting infrastructure deployment")
        try:
            deployment_result = deployer.deploy(test_config)
        except AzureOperationError as exc:
            raise click.ClickException(str(exc)) from exc

    target_url = (deployment_result or {}).get("url") or test_config.application.external_url
    if target_url and not target_url.startswith(("http://", "https://")):
        target_url = f"https://{target_url}"
    if target_url:
        # Propagate resolved URL so the load test client can pass it to ALT engines
        test_config.application.external_url = target_url
        if skip_health_check:
            _LOG.warning("Skipping health check (--skip-health-check). URL: %s", target_url)
        else:
            _LOG.info("Waiting for application readiness at %s", target_url)
            health_checker.wait_until_ready(target_url)
    else:
        _LOG.warning("No target URL available for health checks; skipping readiness validation.")

    _LOG.info("Executing load test scenario '%s'", selected_scenario.name)
    try:
        execution = load_test_client.execute(test_config, selected_scenario)
    except AzureOperationError as exc:
        raise click.ClickException(str(exc)) from exc

    _LOG.info("Collecting metrics and generating report")
    try:
        report: TestReport = metrics_collector.collect(test_config, execution, selected_scenario)
    except HarnessError as exc:
        raise click.ClickException(str(exc)) from exc

    try:
        report_path = report_generator.generate(report, test_config, reports_dir)
    except FileNotFoundError as exc:
        raise click.ClickException(str(exc)) from exc

    execution_record = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "configuration": test_config.metadata,
        "scenario": selected_scenario.name,
        "deployment": deployment_result or {},
        "execution": asdict(execution),
        "report": {
            "id": report.report_id,
            "path": str(report_path),
            "summary": report.summary,
            "metrics": report.metrics,
            "recommendations": report.recommendations,
        },
    }
    record_path = executions_dir / f"{execution.execution_id}.json"
    record_path.write_text(json.dumps(execution_record, indent=2), encoding="utf-8")

    if not skip_cleanup:
        _LOG.info("Performing resource cleanup")
        try:
            cleanup_manager.dispose(test_config, execution, deployment_result)
        except AzureOperationError as exc:
            raise click.ClickException(str(exc)) from exc

    click.echo(f"Execution complete. Report available at {report_path}")
