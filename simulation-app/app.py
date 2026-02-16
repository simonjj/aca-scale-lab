"""
Simulation target app for performance testing.
Behaves fast or slow depending on ENV configuration.
"""

import asyncio
import os
import random
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.responses import PlainTextResponse

# --------------- Configuration from ENV ---------------
RESPONSE_DELAY_MS = int(os.getenv("RESPONSE_DELAY_MS", "0"))
DELAY_VARIANCE_MS = int(os.getenv("DELAY_VARIANCE_MS", "0"))
CPU_BURN_MS = int(os.getenv("CPU_BURN_MS", "0"))
MEMORY_BLOAT_MB = int(os.getenv("MEMORY_BLOAT_MB", "0"))
ERROR_RATE = float(os.getenv("ERROR_RATE", "0.0"))
RESPONSE_SIZE_BYTES = int(os.getenv("RESPONSE_SIZE_BYTES", "64"))
STARTUP_DELAY_S = int(os.getenv("STARTUP_DELAY_S", "0"))
READINESS_DELAY_S = int(os.getenv("READINESS_DELAY_S", "0"))

# --------------- State ---------------
_ballast: bytes | None = None
_ready_at: float = 0.0
_stats = {"requests": 0, "errors": 0, "total_latency_ms": 0.0}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _ballast, _ready_at
    if STARTUP_DELAY_S > 0:
        time.sleep(STARTUP_DELAY_S)
    if MEMORY_BLOAT_MB > 0:
        _ballast = b"\x00" * (MEMORY_BLOAT_MB * 1024 * 1024)
    _ready_at = time.monotonic() + READINESS_DELAY_S
    yield
    _ballast = None


app = FastAPI(lifespan=lifespan)


def _cpu_burn(ms: int):
    """Busy-loop for the given number of milliseconds."""
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        _ = sum(range(200))


def _compute_delay() -> float:
    """Return the total artificial delay in seconds."""
    base = RESPONSE_DELAY_MS
    if DELAY_VARIANCE_MS > 0:
        base += random.randint(0, DELAY_VARIANCE_MS)
    return base / 1000.0


# --------------- Endpoints ---------------

@app.get("/", response_class=PlainTextResponse)
async def root():
    t0 = time.monotonic()
    _stats["requests"] += 1

    # Simulate errors
    if ERROR_RATE > 0 and random.random() < ERROR_RATE:
        _stats["errors"] += 1
        return PlainTextResponse("simulated error", status_code=500)

    # CPU burn (sync, blocks the worker)
    if CPU_BURN_MS > 0:
        _cpu_burn(CPU_BURN_MS)

    # Async sleep delay
    delay = _compute_delay()
    if delay > 0:
        await asyncio.sleep(delay)

    body = "x" * max(RESPONSE_SIZE_BYTES, 1)
    elapsed_ms = (time.monotonic() - t0) * 1000
    _stats["total_latency_ms"] += elapsed_ms
    return PlainTextResponse(body, status_code=200)


@app.get("/health", response_class=PlainTextResponse)
async def health():
    return "ok"


@app.get("/ready", response_class=PlainTextResponse)
async def ready():
    if time.monotonic() < _ready_at:
        return PlainTextResponse("not ready", status_code=503)
    return PlainTextResponse("ready", status_code=200)


@app.get("/config", response_class=PlainTextResponse)
async def config():
    lines = [
        f"RESPONSE_DELAY_MS={RESPONSE_DELAY_MS}",
        f"DELAY_VARIANCE_MS={DELAY_VARIANCE_MS}",
        f"CPU_BURN_MS={CPU_BURN_MS}",
        f"MEMORY_BLOAT_MB={MEMORY_BLOAT_MB}",
        f"ERROR_RATE={ERROR_RATE}",
        f"RESPONSE_SIZE_BYTES={RESPONSE_SIZE_BYTES}",
        f"STARTUP_DELAY_S={STARTUP_DELAY_S}",
        f"READINESS_DELAY_S={READINESS_DELAY_S}",
    ]
    return "\n".join(lines)


@app.get("/stats", response_class=PlainTextResponse)
async def stats():
    avg = 0.0
    if _stats["requests"] > 0:
        avg = _stats["total_latency_ms"] / _stats["requests"]
    lines = [
        f"requests={_stats['requests']}",
        f"errors={_stats['errors']}",
        f"avg_latency_ms={avg:.2f}",
    ]
    return "\n".join(lines)


@app.post("/reset-stats", response_class=PlainTextResponse)
async def reset_stats():
    _stats["requests"] = 0
    _stats["errors"] = 0
    _stats["total_latency_ms"] = 0.0
    return "ok"
