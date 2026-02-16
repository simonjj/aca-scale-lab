"""Cleanup of Azure artifacts created during test execution."""

from __future__ import annotations

import subprocess
from typing import Any, Dict, Optional

from models.entities import TestConfiguration, TestExecution  # type: ignore[import-not-found]
from models.exceptions import AzureOperationError  # type: ignore[import-not-found]
from services.azure_auth import AzureContext  # type: ignore[import-not-found]
from utils.az_cli import resolve_az_binary  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.cleanup.manager")


class CleanupManager:
    """Remove Azure resources after a test run when requested."""

    def __init__(self, credential: Any, azure_context: AzureContext) -> None:
        self.credential = credential
        self.azure_context = azure_context

    def dispose(
        self,
        config: TestConfiguration,
        execution: TestExecution,
        deployment_result: Optional[Dict[str, Any]],
    ) -> None:
        if not config.cleanup.auto_cleanup:
            _LOG.info("Auto-cleanup disabled; leaving resources in place.")
            return

        if not deployment_result or not deployment_result.get("container_app_name"):
            _LOG.info("No deployment metadata available; skipping cleanup step.")
            return

        resource_group = deployment_result.get("resource_group")
        container_app = deployment_result.get("container_app_name")

        command = [
            resolve_az_binary(),
            "containerapp",
            "delete",
            "--name",
            container_app,
            "--resource-group",
            resource_group,
            "--yes",
        ]
        _LOG.info("Cleaning up container app via Azure CLI: %s", " ".join(command))
        try:
            subprocess.run(command, check=True, capture_output=True, text=True)
        except FileNotFoundError:  # pragma: no cover - requires Azure CLI
            _LOG.warning("Azure CLI not available; manual cleanup required for container app %s.", container_app)
        except subprocess.CalledProcessError as exc:  # pragma: no cover - CLI failure
            stderr = exc.stderr.strip() if exc.stderr else "Failed to cleanup container app."
            raise AzureOperationError(stderr) from exc

        _LOG.info("Cleanup complete for execution %s", execution.execution_id)
