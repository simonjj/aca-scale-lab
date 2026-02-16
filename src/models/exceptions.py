"""Shared exception hierarchy for the harness."""

from __future__ import annotations


class HarnessError(Exception):
    """Base exception for all harness-related failures."""


class ConfigurationError(HarnessError):
    """Raised when configuration files are invalid or missing."""


class AzureOperationError(HarnessError):
    """Raised when Azure operations fail."""


class ValidationError(HarnessError):
    """Raised when input validation fails."""
