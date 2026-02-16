# Simulation App – Deploy Documentation

## Image

- **Registry:** `simon.azurecr.io` (anonymous pull enabled – publicly accessible)
- **Repository:** `simulation-app`
- **Tag:** `latest`
- **Full reference:** `simon.azurecr.io/simulation-app:latest`

> The registry has anonymous pull enabled. Anyone can `docker pull simon.azurecr.io/simulation-app:latest` without authentication. No registry credentials are needed when deploying to Container Apps or other runtimes.

## Build & Push

The image is built and pushed using ACR Tasks (no local Docker daemon needed):

```bash
cd simulation-app
az acr build --registry simon --image simulation-app:latest .
```

## Container Configuration

### Ports

| Port | Purpose |
|------|---------|
| 8080 | HTTP (default, override with `PORT`) |

### Environment Variables

All optional. Defaults produce a fast, error-free server.

| Variable | Default | Description |
|---|---|---|
| `PORT` | `8080` | Listen port |
| `WORKERS` | `4` | Uvicorn worker count |
| `RESPONSE_DELAY_MS` | `0` | Fixed artificial delay per request (ms) |
| `DELAY_VARIANCE_MS` | `0` | Random 0–N ms added on top of the fixed delay |
| `CPU_BURN_MS` | `0` | Busy-loop CPU burn per request (ms) |
| `MEMORY_BLOAT_MB` | `0` | Allocate N MB of ballast memory at startup |
| `ERROR_RATE` | `0.0` | Fraction of requests that return HTTP 500 (0.0–1.0) |
| `RESPONSE_SIZE_BYTES` | `64` | Size of the response body |
| `STARTUP_DELAY_S` | `0` | Blocking sleep during container startup |
| `READINESS_DELAY_S` | `0` | Seconds after startup before `/ready` returns 200 |

### Endpoints

| Path | Method | Description |
|---|---|---|
| `/` | GET | Main workload endpoint (affected by all delay/error knobs) |
| `/health` | GET | Liveness probe – always returns `200 ok` |
| `/ready` | GET | Readiness probe – returns `503` until `READINESS_DELAY_S` elapses |
| `/config` | GET | Dumps current ENV configuration |
| `/stats` | GET | Returns request count, error count, avg latency |
| `/reset-stats` | POST | Resets the stats counters |

## Deployment to Azure Container Apps

### Prerequisites

- Resource group and Container Apps Environment already exist.
- No registry credentials needed – the registry allows anonymous pull.

### Deploy command

```bash
az containerapp create \
  --name simulation-app \
  --resource-group <RESOURCE_GROUP> \
  --environment <CONTAINER_APP_ENV> \
  --image simon.azurecr.io/simulation-app:latest \
  --registry-server simon.azurecr.io \          # no credentials needed (anonymous pull) \
  --target-port 8080 \
  --ingress external \
  --min-replicas 1 \
  --max-replicas 10 \
  --cpu 0.5 \
  --memory 1.0Gi \
  --env-vars \
    RESPONSE_DELAY_MS=0 \
    DELAY_VARIANCE_MS=0 \
    CPU_BURN_MS=0 \
    MEMORY_BLOAT_MB=0 \
    ERROR_RATE=0.0 \
    RESPONSE_SIZE_BYTES=64
```

### Update environment variables (no rebuild needed)

```bash
az containerapp update \
  --name simulation-app \
  --resource-group <RESOURCE_GROUP> \
  --set-env-vars \
    RESPONSE_DELAY_MS=500 \
    ERROR_RATE=0.1
```

## Example Profiles

### Fast (baseline)

```
RESPONSE_DELAY_MS=0  CPU_BURN_MS=0  ERROR_RATE=0.0
```

### Slow & sluggish

```
RESPONSE_DELAY_MS=800  DELAY_VARIANCE_MS=400  CPU_BURN_MS=50
```

### Error-prone

```
ERROR_RATE=0.25  RESPONSE_DELAY_MS=200
```

### Memory-heavy slow start

```
MEMORY_BLOAT_MB=512  STARTUP_DELAY_S=15  READINESS_DELAY_S=30  RESPONSE_DELAY_MS=100
```
