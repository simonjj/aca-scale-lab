"""Configuration loading and validation utilities."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from jsonschema import Draft7Validator, exceptions as jsonschema_exceptions

from .exceptions import ConfigurationError


class ConfigLoader:
    """Load and validate YAML configuration files against a JSON schema."""

    def __init__(self, schema_path: Path) -> None:
        self._schema_path = schema_path
        self._schema_cache: Optional[Dict[str, Any]] = None

    def load(self, config_path: Path) -> Dict[str, Any]:
        """Load, validate, and return configuration data as a dictionary."""
        if not config_path.exists():
            raise ConfigurationError(f"Configuration file not found: {config_path}")

        with config_path.open("r", encoding="utf-8") as handle:
            try:
                data = yaml.safe_load(handle) or {}
            except yaml.YAMLError as exc:  # pragma: no cover - defensive
                raise ConfigurationError(f"Failed to parse YAML: {exc}") from exc

        self.validate(data)
        return data

    def validate(self, data: Dict[str, Any]) -> None:
        """Validate configuration data against the JSON schema."""
        try:
            Draft7Validator(self.schema).validate(data)
        except jsonschema_exceptions.ValidationError as exc:
            raise ConfigurationError(str(exc)) from exc

    @property
    def schema(self) -> Dict[str, Any]:
        """Lazy-load the JSON schema from disk."""
        if self._schema_cache is None:
            if not self._schema_path.exists():
                raise ConfigurationError(
                    f"Schema file not found: {self._schema_path}"  # pragma: no cover
                )
            self._schema_cache = yaml.safe_load(self._schema_path.read_text(encoding="utf-8"))
        return self._schema_cache
