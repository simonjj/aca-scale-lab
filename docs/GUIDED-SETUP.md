# 🤖 ACA Scale Lab — AI-Guided Setup

> **Don't read this doc line-by-line.** Instead, open it in GitHub Copilot Chat and let the AI walk you through it interactively.

## Quick Start with Copilot

1. Open this repo in **VS Code** (or GitHub Codespaces)
2. Open **GitHub Copilot Chat** (`Ctrl+Shift+I`)
3. Type: **`@workspace /prompt scale-lab-guide`**
4. Follow the interactive guide — Copilot will check your environment, deploy infrastructure, configure tests, and help you interpret results.

---

## Manual Walkthrough

If you prefer to do it yourself, here's the same flow:

### Prerequisites

| Tool | Required | Install |
|---|---|---|
| Python 3.11+ | ✅ | [python.org](https://python.org) |
| Azure CLI | ✅ | [aka.ms/installazurecli](https://aka.ms/installazurecli) |
| Azure subscription | ✅ | [Free trial](https://azure.microsoft.com/free/) |
| Azure Developer CLI | Optional | [aka.ms/azd](https://aka.ms/azd) |
| Docker Desktop | For quickstart only | [docker.com](https://docker.com) |

### Step 1: Clone and Install

```bash
git clone https://github.com/simonjj/aca-scaler-lab.git
cd aca-scaler-lab
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### Step 2: Deploy to Azure

**Option A — Azure Developer CLI (recommended)**:
```bash
azd auth login
azd up
# Choose a name and region when prompted
```

**Option B — Azure CLI**:
```bash
az login
az group create --name rg-aca-scalelab --location eastus
az deployment group create \
  --resource-group rg-aca-scalelab \
  --template-file infra/main.bicep \
  --parameters environmentName=scalelab location=eastus
```

Note the **app URL** from the deployment output.

### Step 3: Create Test Configuration

```bash
cd src
python -m cli init --output ../my-test.yaml
```

Edit `my-test.yaml` and update:
- `application.external_url` → your app URL from Step 2
- `deployment.azure.resource_group` → your resource group
- `load_testing.azure_load_testing.resource_name` → your ALT resource name

### Step 4: Run a Performance Test

```bash
python -m cli --config ../my-test.yaml run --skip-deploy
```

### Step 5: View Results

```bash
python -m cli report --list
```

### Step 6: Compare Configurations

Change scaling settings in your YAML, re-run, then compare:

```bash
python -m cli compare <exec-1> <exec-2> --metric p95_latency_ms
```

### Step 7: Clean Up

```bash
# With azd:
azd down

# With Azure CLI:
az group delete --name rg-aca-scalelab --yes --no-wait
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Copilot prompt doesn't work | Ensure `.github/copilot-instructions.md` exists; try pasting the guide content directly into chat |
| `azd up` fails | Run `azd auth login` first; check your subscription has Container Apps available in the chosen region |
| ALT extension missing | Run `az extension add --name load` |
| Container image pull error | The default `simon.azurecr.io/simulation-app:latest` is a sample; for custom apps, push to your own ACR |

---

## Choose Your Path

| I want to... | Do this |
|---|---|
| Deploy to Azure with one command | `azd up` → [azure.yaml](../azure.yaml) |
| Get AI guidance through setup | Open Copilot Chat → `@workspace /prompt scale-lab-guide` |
| Try locally without Azure | `cd quickstart && docker compose up` → [Quickstart README](../quickstart/README.md) |
| Use a web UI instead of CLI | `cd scale-lab-ui && uvicorn app.main:app --reload` → [UI README](../scale-lab-ui/README.md) |
| Understand the CLI commands | [User Manual](user-manual.md) |
| Read the full config schema | [Config Schema](../schemas/config-schema.json) |
