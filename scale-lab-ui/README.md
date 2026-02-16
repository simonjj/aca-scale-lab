# ACA Scale Lab UI

Web-based GUI for the Azure Container Apps Scale Testing Lab.

## Quick Start

```bash
cd scale-lab-ui
uv pip install -e .
uvicorn app.main:app --reload --port 8080
```

Open http://localhost:8080

## Docker

```bash
docker build -t aca-scale-lab-ui .
docker run -p 8080:8080 aca-scale-lab-ui
```

## Features

1. **Simulation App Profiles** — Fast, Slow, Baseline, or Advanced (custom ENV vars)
2. **Workload Profile Selection** — Consumption, D4–D32, E4–E32; multi-select for VS comparisons
3. **Load Intensity Presets** — Smoke, Moderate, Stress, Extreme
4. **Scaling Strategies** — Balanced, Aggressive, Conservative
5. **Pre-Flight Checks** — Validates Azure CLI, login, ALT extension, resource group access
6. **Live Execution Tracking** — Real-time progress updates with polling
7. **Interactive Reports** — Chart.js latency/throughput charts, percentile tables, recommendations

## Architecture

- **Backend**: FastAPI (Python 3.11+)
- **Frontend**: Vanilla HTML/CSS/JS with Chart.js
- **Package Manager**: uv
- **Auth**: Azure Managed Identity / Azure CLI
- **Orchestration**: Generates YAML configs compatible with the parent harness CLI, then executes them

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Main UI |
| GET | `/api/profiles` | Available presets and profile metadata |
| POST | `/api/preview` | Preview generated YAML configs |
| POST | `/api/preflight` | Run pre-flight checks |
| POST | `/api/run` | Launch a scale test |
| GET | `/api/run/{id}` | Poll run status |
| GET | `/api/runs` | List all runs |
