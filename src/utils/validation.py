"""Helper utilities for JSON schema validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from jsonschema import Draft7Validator, exceptions as jsonschema_exceptions  # type: ignore[import-not-found]


class SchemaValidationError(Exception):
    """Raised when validation against a schema fails."""


def load_schema(path: Path) -> Dict[str, Any]:
    """Load a JSON schema from disk."""
    if not path.exists():
        raise FileNotFoundError(f"Schema file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate(instance: Dict[str, Any], schema: Dict[str, Any]) -> None:
    """Validate the given instance using the provided schema."""
    validator = Draft7Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda err: err.path)
    if errors:
        first = errors[0]
        raise SchemaValidationError(first.message)
