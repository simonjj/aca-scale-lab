"""Azure authentication helpers."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from azure.identity import AzureCliCredential, DefaultAzureCredential  # type: ignore[import-not-found]

from utils.az_cli import resolve_az_binary  # type: ignore[import-not-found]


@dataclass
class AzureContext:
    """Represents subscription-level Azure context information."""

    subscription_id: str
    tenant_id: str


class AzureAuthenticator:
    """Factory for Azure credentials and subscription context."""

    def __init__(self, use_cli: bool = True) -> None:
        self.use_cli = use_cli

    def get_credential(self):
        """Return a credential that can be used with Azure SDK clients."""
        if self.use_cli:
            return AzureCliCredential()  # type: ignore[return-value]
        return DefaultAzureCredential(exclude_interactive_browser_credential=False)

    def get_context(self) -> AzureContext:
        """Retrieve the current subscription and tenant information via Azure CLI."""
        az_path = self._resolve_az_cli()
        command = [az_path, "account", "show", "--output", "json"]
        try:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
            )
        except (OSError, subprocess.CalledProcessError) as exc:  # pragma: no cover - requires CLI
            raise RuntimeError("Failed to query Azure CLI account information") from exc

        payload = json.loads(result.stdout)
        return AzureContext(subscription_id=payload["id"], tenant_id=payload["tenantId"])

    @staticmethod
    def _resolve_az_cli() -> str:
        """Locate the Azure CLI binary."""
        return resolve_az_binary()
