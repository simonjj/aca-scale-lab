# ACA Scale Lab — Delivery Plan

> **Goal**: Make the ACA Performance Testing Harness simple, accessible, documented, reliable, and easy to use for a broad spectrum of users — from CLI power-users to first-time Azure explorers.

---

## Audience Segments

| Persona | Skill level | Preferred experience |
|---|---|---|
| **Platform engineer** | Advanced | CLI + config YAML, `azd up` |
| **Developer evaluating ACA** | Intermediate | Guided walkthrough, AI copilot |
| **Conference attendee / workshop** | Beginner | One-click quickstart, zero setup |

---

## Three Delivery Paths

### Path 1 — `azd` Template (`azd init` / `azd up`)

**What**: A first-class Azure Developer CLI template so users can deploy the entire lab with a single command.

**Deliverables**:
- `azure.yaml` at repo root — azd manifest referencing `./infra/`
- `./infra/main.bicep` — orchestrates all Azure resources (ACA env, simulation app, Azure Load Testing, Log Analytics)
- `./infra/main.parameters.json` — parameterized defaults
- `./infra/modules/` — symlinks/copies of existing Bicep modules
- Post-provision hook that installs Python deps and prints next steps

**User experience**:
```bash
azd auth login
azd init -t simonjj/aca-scaler-lab
azd up          # deploys infra + simulation app
# then run tests:
python -m cli --config ecommerce-test.yaml run
```

### Path 2 — AI Agentic Guided Setup

**What**: A Copilot-optimized prompt file and interactive guide that any AI coding assistant can use to walk users through the lab step-by-step.

**Deliverables**:
- `.github/prompts/scale-lab-guide.prompt.md` — structured prompt for GitHub Copilot Chat
- `docs/GUIDED-SETUP.md` — human-readable version with decision trees
- Contextual awareness of user's environment (OS, Azure subscription, existing resources)

**User experience**:
1. Open repo in VS Code / Codespaces
2. Open Copilot Chat → `/prompt scale-lab-guide`
3. Agent asks 3 questions (subscription, region, test goal)
4. Agent generates a custom `config.yaml` and runs deployment

### Path 3 — Docker Compose Quickstart (Creative Path)

**What**: A fully self-contained `docker-compose.yaml` that spins up the simulation app locally and runs a JMeter load test — no Azure account required. Perfect for workshops, demos, and local experimentation.

**Deliverables**:
- `quickstart/docker-compose.yaml` — simulation app + JMeter runner + results viewer
- `quickstart/README.md` — 3-step instructions
- `quickstart/jmeter/` — JMeter image config with pre-loaded test plan
- Results served via a lightweight HTML report viewer

**User experience**:
```bash
cd quickstart
docker compose up
# Open http://localhost:9090 for live results dashboard
```

---

## Cross-cutting Deliverables

| Item | Purpose |
|---|---|
| `git-instructions.md` | Git operations for the maintainer to run |
| Updated `README.md` reference | Points to all three paths |
| Secret scan | Ensure zero secrets in repo |

---

## Implementation Order

1. ✅ Analyze codebase (done)
2. 📝 Create this delivery plan (this file)
3. 🔧 Path 1: azd template
4. 🤖 Path 2: AI agentic guide
5. 🐳 Path 3: Docker Compose quickstart (sub-agent)
6. 📋 Git instructions + final checks
