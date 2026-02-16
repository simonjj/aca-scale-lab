"""Cross-platform Azure CLI resolution."""

from __future__ import annotations

import shutil
import sys
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def resolve_az_binary() -> str:
    """Return the correct ``az`` executable name for the current platform."""
    if sys.platform == "win32":
        for candidate in ("az.cmd", "az"):
            if shutil.which(candidate):
                return candidate
        return "az.cmd"
    if Path("/usr/bin/az").exists():
        return "/usr/bin/az"
    return "az"
