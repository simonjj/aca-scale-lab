"""Application health validation prior to running load tests."""

from __future__ import annotations

import time
from typing import Optional

import requests  # type: ignore[import-not-found]
from requests import RequestException  # type: ignore[import-not-found]

from models.exceptions import HarnessError  # type: ignore[import-not-found]
from utils.logging import get_logger  # type: ignore[import-not-found]

_LOG = get_logger("orchestrator.deployer.health")


class HealthChecker:
    """Poll an application endpoint until it becomes healthy."""

    def __init__(self, *, timeout: int = 300, interval: int = 10) -> None:
        self.default_timeout = timeout
        self.interval = interval

    def wait_until_ready(self, url: str, *, timeout: Optional[int] = None) -> None:
        deadline = time.monotonic() + (timeout or self.default_timeout)
        last_error: Optional[str] = None

        while time.monotonic() < deadline:
            try:
                response = requests.get(url, timeout=5)
                if response.status_code < 400:
                    _LOG.info("Health check succeeded for %s", url)
                    return
                last_error = f"Received status {response.status_code}"
            except RequestException as exc:  # pragma: no cover - network dependent
                last_error = str(exc)

            _LOG.debug("Health check not ready yet (%s); retrying in %s seconds", last_error, self.interval)
            time.sleep(self.interval)

        raise HarnessError(f"Application at {url} did not become healthy: {last_error}")
