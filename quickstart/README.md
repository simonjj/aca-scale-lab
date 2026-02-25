# 🚀 Zero-to-Load-Test in 60 Seconds

**No Azure account. No cloud bill. Just Docker and two minutes of your time.**

Spin up a realistic performance testing lab on your laptop — a production-like simulation app, a JMeter load generator pushing 50 concurrent users, and a beautiful HTML dashboard to explore the results. All in a single `docker compose up`.

---

## 📋 Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | 4.x+ (with Compose V2) | Allocate ≥ 4 GB RAM |

That's it. Seriously.

---

## ⚡ Three Steps to Glory

### 1. Clone the repo

```bash
git clone https://github.com/simonjj/aca-scaler-lab.git
cd aca-scaler-lab/quickstart
```

### 2. Launch the lab

```bash
docker compose up --build
```

Grab a coffee ☕ — the first build takes about a minute. After that, JMeter will hammer the simulation app for **2 minutes** with 50 virtual users.

### 3. View the dashboard

Once the load test finishes, open your browser:

> **http://localhost:9090**

You'll see the full JMeter HTML dashboard: response times, throughput graphs, error percentages, and more.

---

## 🔬 What's Happening Under the Hood

```
┌────────────────┐       HTTP        ┌─────────────────────┐
│   JMeter        │ ───────────────▶ │   Simulation App     │
│   (load-test)   │   50 threads     │   (FastAPI + Uvicorn)│
│                 │   120s duration   │                      │
└────────────────┘                   └─────────────────────┘
        │                                     │
        ▼                                     ▼
  results.jtl                          /health  → healthcheck
  HTML dashboard                       /config  → view settings
        │                              /stats   → live counters
        ▼
┌────────────────┐
│   Nginx         │
│ (results-viewer)│  ◀── http://localhost:9090
└────────────────┘
```

1. **simulation-app** starts first and waits for a passing healthcheck.
2. **load-test** (JMeter) fires up, runs `baseline.jmx` with 50 threads over a 30-second ramp-up, sustains for 120 seconds, then generates an HTML report.
3. **results-viewer** (Nginx) serves the generated dashboard so you can explore it in your browser.

The simulation app is a fully configurable FastAPI service that lets you dial in realistic latency, CPU load, error rates, and payload sizes — the same app used in the full Azure Container Apps scale lab.

---

## 🎛️ Customize the Simulation App

Want to see what happens under different conditions? Tweak the environment variables in `docker-compose.yaml` or create a `.env` file (see `.env.example`):

| Variable | Default | What it does |
|----------|---------|-------------|
| `RESPONSE_DELAY_MS` | `15` | Average artificial latency per request (ms) |
| `DELAY_VARIANCE_MS` | `10` | Random jitter added to delay (ms) |
| `CPU_BURN_MS` | `2` | Busy-loop CPU work per request (ms) |
| `ERROR_RATE` | `0.005` | Fraction of requests returning HTTP 500 |
| `RESPONSE_SIZE_BYTES` | `512` | Size of response body |
| `MEMORY_BLOAT_MB` | `0` | Resident memory ballast (MB) |
| `STARTUP_DELAY_S` | `0` | Delay before app starts |
| `READINESS_DELAY_S` | `0` | Delay before /ready returns 200 |
| `WORKERS` | `4` | Uvicorn worker processes |

**Example: Simulate a slow, error-prone service**

```bash
# Edit docker-compose.yaml or export in your shell:
RESPONSE_DELAY_MS=200 CPU_BURN_MS=50 ERROR_RATE=0.1 docker compose up --build
```

---

## 🔌 Bring Your Own App

Want to load-test **your** service instead of the simulation app? Replace the `simulation-app` service in `docker-compose.yaml` with your own container:

```yaml
services:
  simulation-app:                # keep the service name so JMeter can reach it
    image: myregistry.azurecr.io/my-app:latest   # ← your image
    ports:
      - "8080:80"
    environment:
      PORT: "80"                 # whatever your app needs
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:80/health"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 10s
```

**Requirements for your app:**
- Expose an HTTP endpoint on the port mapped above (default `80`)
- Provide a healthcheck path (update the `healthcheck.test` command to match)
- JMeter will hit `http://simulation-app:80/` by default — if your app serves on a different path, update the JMeter variables:

```bash
docker compose run --rm load-test \
  -n -t /tests/baseline.jmx \
  -JTARGET_HOST=simulation-app \
  -JTARGET_PORT=80 \
  -JTARGET_PROTOCOL=http \
  -JTHREADS=50 -JDURATION=120 -JRAMP_UP=30 \
  -l /results/results.jtl -e -o /results/dashboard
```

> **Tip:** If your app is already running outside Docker (e.g., on `localhost:3000`), use `host.docker.internal` as the target host instead of replacing the service:
> ```bash
> docker compose run --rm load-test \
>   -n -t /tests/baseline.jmx \
>   -JTARGET_HOST=host.docker.internal -JTARGET_PORT=3000 \
>   -JTHREADS=50 -JDURATION=120 -JRAMP_UP=30 \
>   -l /results/results.jtl -e -o /results/dashboard
> ```

---

## 🛒 Run the eCommerce Ramp Scenario

Want to simulate a traffic spike instead of a steady baseline? Swap the test plan:

```bash
docker compose run --rm \
  -e webapp_host=simulation-app \
  -e webapp_protocol=http \
  -e threads=100 \
  -e duration=300 \
  -e ramp_up=60 \
  -e min_rps=100 \
  -e max_rps=5000 \
  -e ramp_up_phase=60 \
  -e hold_phase=120 \
  -e ramp_down_phase=60 \
  -e total_vus=100 \
  load-test \
  -n -t /tests/ecommerce-ramp.jmx \
  -l /results/ecommerce-results.jtl \
  -e -o /results/ecommerce-dashboard
```

Then visit **http://localhost:9090** (you may need to restart the results-viewer or point Nginx to the new dashboard folder).

---

## 🧹 Cleanup

```bash
# Stop everything and remove containers
docker compose down

# Also wipe the built images
docker compose down --rmi local

# Clear results for a fresh run (macOS/Linux)
rm -rf results/dashboard results/results.jtl

# Clear results for a fresh run (Windows PowerShell)
# Remove-Item -Recurse -Force results/dashboard, results/results.jtl
```

> **Tip:** JMeter won't overwrite an existing `/results/dashboard` directory. Always clear results between runs.

---

## 🐛 Troubleshooting

| Problem | Fix |
|---------|-----|
| **Port 8080 already in use** | Change the host port in `docker-compose.yaml`: `"8081:80"` |
| **Port 9090 already in use** | Change the host port: `"9091:80"` under `results-viewer` |
| **JMeter errors out immediately** | Make sure Docker has at least **4 GB** of memory allocated |
| **Dashboard is empty / 403** | JMeter may still be running — wait for `load-test` to exit, then refresh |
| **"directory not empty" from JMeter** | Delete `results/dashboard/` before re-running: `rm -rf results/dashboard` |
| **Build fails on first run** | Check your internet connection — Docker needs to pull base images |
| **Simulation app shows 0 requests** | Verify `simulation-app` healthcheck passes: `docker compose ps` |

---

## 🚀 Ready for the Real Thing?

This quickstart is a local preview of the **ACA Scale Lab** — a full performance testing framework for Azure Container Apps. When you're ready to test at cloud scale:

1. Head back to the [main README](../README.md)
2. Set up your Azure environment
3. Use the CLI tool in `src/` to orchestrate real load tests with Azure Load Testing

Happy testing! 🎯
