"""Azure Load Testing execution client."""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Any

from models.entities import LoadTestScenario, TestConfiguration, TestExecution  # type: ignore[import-not-found]
from models.exceptions import AzureOperationError  # type: ignore[import-not-found]
from services.azure_auth import AzureContext  # type: ignore[import-not-found]
from utils.az_cli import resolve_az_binary  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.tester.load_test")


class LoadTestClient:
    """Run load testing scenarios via Azure Load Testing or fall back to simulation."""

    def __init__(
        self,
        credential: Any,
        azure_context: AzureContext,
        *,
        scenarios_root: Path = Path("load-tests/scenarios"),
    ) -> None:
        self.credential = credential
        self.azure_context = azure_context
        self.scenarios_root = scenarios_root

    def execute(self, config: TestConfiguration, scenario: LoadTestScenario) -> TestExecution:
        execution_id = f"run-{uuid.uuid4().hex[:8]}"
        test_id = f"{self._slug(config.name)}-{self._slug(scenario.name)}"

        script_path = scenario.test_script
        if script_path is None:
            script_path = (self.scenarios_root / f"{scenario.name}.jmx").resolve()
        else:
            script_path = script_path.resolve()

        payload: dict[str, Any] = {}
        status = "succeeded"
        fallback_note: dict[str, Any] = {}

        should_execute_cli = bool(config.load_testing_resource and config.deployment and script_path.exists())

        if should_execute_cli and config.deployment:
            try:
                self._ensure_resource_group(
                    config.deployment.resource_group,
                    config.deployment.location,
                )
            except FileNotFoundError:
                message = (
                    f"Azure CLI not found while ensuring resource group {config.deployment.resource_group}."
                )
                _LOG.warning("%s Falling back to simulated load test execution.", message)
                status = "simulated"
                fallback_note = {"reason": message}
                should_execute_cli = False
            except AzureOperationError as exc:
                message = (
                    f"Unable to ensure resource group {config.deployment.resource_group}: {exc}"
                )
                _LOG.warning("%s. Falling back to simulated load test execution.", message)
                status = "simulated"
                fallback_note = {"reason": message}
                should_execute_cli = False

        if should_execute_cli and config.deployment:
            try:
                self._ensure_test(
                    test_id=test_id,
                    resource_name=config.load_testing_resource.resource_name,
                    resource_group=config.deployment.resource_group,
                    script_path=script_path,
                    scenario=scenario,
                    target_url=config.application.external_url,
                )
            except AzureOperationError as exc:
                _LOG.warning("Failed to ensure test definition: %s. Falling back to simulated.", exc)
                status = "simulated"
                fallback_note = {"reason": str(exc)}
                should_execute_cli = False

        if should_execute_cli and config.deployment:
            command = [
                resolve_az_binary(),
                "load",
                "test-run",
                "create",
                "--load-test-resource",
                config.load_testing_resource.resource_name,
                "--resource-group",
                config.deployment.resource_group,
                "--test-run-id",
                execution_id,
                "--test-id",
                test_id,
                "--display-name",
                f"{config.name}-{scenario.name}",
                "--output",
                "json",
            ]
            if scenario.parameters:
                command.extend(["--env"])
                command.extend(
                    [
                        f"{key}={value}"
                        for key, value in scenario.parameters.items()
                    ]
                )
            _LOG.info("Running Azure Load Testing command: %s", " ".join(command))
            try:
                result = subprocess.run(
                    command,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                payload = json.loads(result.stdout or "{}")
                status = payload.get("status", "succeeded").lower()
            except FileNotFoundError as exc:  # pragma: no cover - external dependency
                _LOG.warning("Azure CLI not found. Falling back to simulated load test execution.")
                status = "simulated"
            except subprocess.CalledProcessError as exc:  # pragma: no cover - external dependency
                stderr = (exc.stderr or "").strip()
                stdout = (exc.stdout or "").strip()
                combined = "\n".join(part for part in (stderr, stdout) if part)
                diagnostic = combined or "Azure Load Testing command failed."
                lower_msg = diagnostic.lower()
                transient_tokens = (
                    "not recognized by the system",
                    "no module named 'azure'",
                    "error while finding module specification",
                    "requires the extension",
                    "resourcegroupnotfound",
                    "the resource group",
                    "could not be found",
                    "please run 'az login'",
                    "insufficient",
                    "resourcenotfound",
                    "was not found",
                )
                if any(token in lower_msg for token in transient_tokens):
                    _LOG.warning(
                        "Azure CLI unavailable (%s). Falling back to simulated load test execution.",
                        diagnostic,
                    )
                    status = "simulated"
                    fallback_note = {
                        "reason": diagnostic,
                        "command": " ".join(command),
                    }
                else:
                    raise AzureOperationError(diagnostic) from exc
        else:
            if not script_path.exists():
                _LOG.warning("Test script %s does not exist. Creating simulated execution result.", script_path)
            else:
                _LOG.warning("Azure Load Testing resource not configured. Returning simulated execution result.")
            status = "simulated"

        return TestExecution(
            test_id=test_id,
            execution_id=execution_id,
            status="completed" if status in {"succeeded", "success"} else status,
            load_test_status=status,
            details={
                "scenario": scenario.name,
                "duration_minutes": scenario.duration_minutes,
                "virtual_users": scenario.virtual_users,
                "command_payload": payload,
                "fallback": fallback_note or None,
            },
        )

    @staticmethod
    def _slug(value: str) -> str:
        return value.lower().replace(" ", "-")

    def _ensure_test(
        self,
        test_id: str,
        resource_name: str,
        resource_group: str,
        script_path: Path,
        scenario: LoadTestScenario,
        target_url: str | None,
    ) -> None:
        """Create (or update) the ALT test definition and upload the JMX script."""
        from urllib.parse import urlparse

        az = resolve_az_binary()

        # Parse target URL into JMeter-friendly env vars
        env_args: list[str] = []
        env_pairs: list[str] = []
        if target_url:
            parsed = urlparse(target_url)
            env_pairs.extend([
                f"webapp_host={parsed.hostname or 'localhost'}",
                f"webapp_protocol={parsed.scheme or 'https'}",
                f"webapp_path={parsed.path or '/'}",
            ])
        # Pass scenario parameters as JMeter properties
        # Divide VUs by engine count — ALT runs full threads on EACH engine
        engine_count_int = int(scenario.parameters.get("engine_instances") or max(1, scenario.virtual_users // 600))
        threads_per_engine = max(1, scenario.virtual_users // engine_count_int)
        env_pairs.append(f"threads={threads_per_engine}")
        env_pairs.append(f"total_vus={scenario.virtual_users}")
        env_pairs.append(f"duration={scenario.duration_minutes * 60}")
        if scenario.ramp_up_time is not None:
            env_pairs.append(f"ramp_up={scenario.ramp_up_time}")
        if scenario.parameters:
            env_pairs.extend(f"{k}={v}" for k, v in scenario.parameters.items())
        if env_pairs:
            env_args = ["--env"] + env_pairs

        # Compute engine instances: use scenario parameter or derive from VU count
        engine_count = scenario.parameters.get("engine_instances")
        if not engine_count:
            engine_count = str(max(1, scenario.virtual_users // 600))

        base_args = [
            "--load-test-resource", resource_name,
            "--resource-group", resource_group,
            "--test-id", test_id,
            "--display-name", test_id,
            "--test-plan", str(script_path),
            "--engine-instances", engine_count,
            "--autostop", "disable",
            "--output", "none",
        ] + env_args

        create_cmd = [az, "load", "test", "create"] + base_args
        _LOG.info("Ensuring ALT test definition: %s", " ".join(create_cmd))
        try:
            subprocess.run(create_cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            if "already exist" in stderr.lower():
                _LOG.info("Test already exists, updating: %s", test_id)
                update_cmd = [az, "load", "test", "update"] + base_args
                try:
                    subprocess.run(update_cmd, check=True, capture_output=True, text=True)
                except subprocess.CalledProcessError as update_exc:
                    update_stderr = (update_exc.stderr or "").strip()
                    raise AzureOperationError(f"Failed to update ALT test: {update_stderr}") from update_exc
            else:
                raise AzureOperationError(f"Failed to create ALT test: {stderr}") from exc

    def _ensure_resource_group(self, resource_group: str, location: str) -> None:
        command = [
            resolve_az_binary(),
            "group",
            "create",
            "--name",
            resource_group,
            "--location",
            location,
            "--output",
            "none",
        ]

        if self.azure_context.subscription_id:
            command.extend(["--subscription", self.azure_context.subscription_id])

        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError:
            raise
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.strip() if exc.stderr else "Failed to ensure resource group."
            raise AzureOperationError(stderr) from exc
