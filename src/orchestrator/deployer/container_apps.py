"""Azure Container Apps deployment orchestration."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from models.entities import TestConfiguration  # type: ignore[import-not-found]
from models.exceptions import AzureOperationError  # type: ignore[import-not-found]
from services.azure_auth import AzureContext  # type: ignore[import-not-found]
from utils.az_cli import resolve_az_binary  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]
from .scaling_config import build_parameters as build_scaling_parameters  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.deployer.container_apps")


class ContainerAppsDeployer:
    """Deploy Azure Container Apps infrastructure using Bicep templates."""

    def __init__(
        self,
        credential: Any,
        azure_context: AzureContext,
        *,
        template_root: Path = Path("infrastructure/bicep"),
    ) -> None:
        self.credential = credential
        self.azure_context = azure_context
        self.template_root = template_root

    def deploy(self, config: TestConfiguration) -> Dict[str, Any]:
        if config.deployment is None:
            raise AzureOperationError("Deployment configuration is required for Container Apps deployment.")

        main_template = self.template_root / "main.bicep"
        if not main_template.exists():
            raise AzureOperationError(
                f"Bicep template not found at {main_template}. Run scaffolding or provide custom templates."
            )

        resource_group = config.deployment.resource_group
        location = config.deployment.location
        self._ensure_resource_group(resource_group, location)
        environment = config.deployment.container_env_name
        container_app_name = self._sanitise_name(config.name)
        container_image = config.application.container_image
        if not container_image:
            raise AzureOperationError("Application container image must be provided in configuration.")

        parameters = {
            "location": {"value": location},
            "environmentName": {"value": environment or f"aca-perf-{container_app_name}"},
            "containerAppName": {"value": container_app_name},
            "containerImage": {"value": container_image},
            "targetPort": {"value": config.application.port},
        }

        if config.application.environment_variables:
            parameters["containerEnvs"] = {"value": config.application.environment_variables}

        if config.application.secrets:
            parameters["containerSecrets"] = {"value": config.application.secrets}

        scaling_params = build_scaling_parameters(config.deployment)
        for key, value in scaling_params.items():
            parameters[key] = {"value": value}

        if config.load_testing_resource and config.load_testing_resource.provision:
            parameters["loadTestingResourceName"] = {"value": config.load_testing_resource.resource_name}

        if config.deployment.use_existing_environment:
            parameters["useExistingEnvironment"] = {"value": True}

        deployment_name = f"aca-perf-{uuid.uuid4().hex[:8]}"
        params_path = self._write_parameters(parameters)
        az_command = [
            resolve_az_binary(),
            "deployment",
            "group",
            "create",
            "--name",
            deployment_name,
            "--resource-group",
            resource_group,
            "--subscription",
            self.azure_context.subscription_id,
            "--template-file",
            str(main_template),
            "--parameters",
            f"@{params_path}",
            "--output",
            "json",
        ]

        _LOG.info("Running Azure deployment: %s", " ".join(az_command))
        try:
            result = subprocess.run(
                az_command,
                check=True,
                capture_output=True,
                text=True,
            )
            payload = json.loads(result.stdout or "{}")
            app_url = self._extract_app_url(payload) or config.application.external_url
            _LOG.info("Deployment succeeded. Container App URL: %s", app_url)
            return {
                "deployed": True,
                "deployment_name": deployment_name,
                "resource_group": resource_group,
                "environment_name": parameters["environmentName"]["value"],
                "container_app_name": container_app_name,
                "url": app_url,
                "raw": payload,
            }
        except FileNotFoundError as exc:  # pragma: no cover - depends on host environment
            _LOG.warning("Azure CLI not found. Skipping actual deployment and returning planned values.")
            return {
                "deployed": False,
                "deployment_name": deployment_name,
                "resource_group": resource_group,
                "environment_name": parameters["environmentName"]["value"],
                "container_app_name": container_app_name,
                "url": config.application.external_url,
                "raw": {},
            }
        except subprocess.CalledProcessError as exc:  # pragma: no cover - requires Azure CLI failure
            stderr = exc.stderr.strip() if exc.stderr else "Azure deployment failed."
            raise AzureOperationError(stderr) from exc
        finally:
            try:
                params_path.unlink(missing_ok=True)
            except OSError:
                _LOG.debug("Failed to remove temporary parameters file %s", params_path)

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
            _LOG.info("Ensured resource group %s in %s", resource_group, location)
        except FileNotFoundError:
            _LOG.warning(
                "Azure CLI not found while ensuring resource group %s. Continuing without creation.",
                resource_group,
            )
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.strip() if exc.stderr else "Failed to ensure resource group."
            raise AzureOperationError(stderr) from exc

    def _write_parameters(self, parameters: Dict[str, Any]) -> Path:
        handle = tempfile.NamedTemporaryFile("w", delete=False, suffix=".json")
        try:
            json.dump({"parameters": parameters}, handle)
        finally:
            handle.close()
        return Path(handle.name)

    @staticmethod
    def _extract_app_url(payload: Dict[str, Any]) -> Optional[str]:
        properties = payload.get("properties", {})
        outputs = properties.get("outputs", {}) if isinstance(properties, dict) else {}
        candidate = outputs.get("containerAppUrl")
        if isinstance(candidate, dict):
            return candidate.get("value")
        if isinstance(candidate, str):
            return candidate
        return None

    @staticmethod
    def _sanitise_name(value: str) -> str:
        slug = re.sub(r"[^a-z0-9-]", "-", value.lower())
        slug = re.sub(r"-+", "-", slug).strip("-")
        return slug[:40] or "aca-app"
