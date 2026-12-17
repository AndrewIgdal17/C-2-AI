# Residential Electrification Data Agent System

A multi-agent LLM system that lets non-technical users ask natural language questions about
messy residential electrification data and receive written reports with summary statistics
and data visualizations.

Built for the conference talk: **"What Can LLMs Do with Messy Residential Electrification Data?"**

## Architecture

```
┌─────────────────────────────────┐
│     Orchestrator Agent          │  ← User-facing. Receives NL question,
│     (FastAPI, always-on)        │     decomposes it, dispatches to sub-agents,
│                                 │     assembles final report.
└──────┬──────────────┬───────────┘
       │              │
       ▼              ▼
┌──────────────┐ ┌──────────────┐
│  Statistics  │ │ Visualization│  ← Each decides what to compute or plot,
│  Sub-Agent   │ │  Sub-Agent   │     then asks the Query Agent for data.
│  (FastAPI)   │ │  (FastAPI)   │
└──────┬───────┘ └──────┬───────┘
       │              │
       ▼              ▼
    ┌─────────────────────┐
    │   Query Sub-Agent   │  ← MCP Server.
    │   (FastMCP)         │     Routes NL requests to validated query tools.
    └─────────┬───────────┘
              │
              ▼
    ┌─────────────────────┐
    │   SQLite Database   │  ← Pre-loaded with residential energy data.
    │   (container)       │
    └─────────────────────┘
```

All agents communicate via HTTP. The Query Agent exposes an MCP server (Model Context Protocol)
over streamable-http. OpenTelemetry traces flow through an OTel Collector to Grafana Tempo,
visualized in Grafana.

## Quick Start (Local with Docker Compose)

### Prerequisites

- Docker and Docker Compose (or Podman with compose)
- An API key for the LLM endpoint

### Steps

```bash
# 1. Clone and navigate
cd data-agents

# 2. Configure environment
cp .env.example .env
# Edit .env and set LLM_API_KEY

# 3. Start all services
cd deploy/local
docker compose up --build

# 4. Open the UI
# Frontend:  http://localhost:3000
# Grafana:   http://localhost:3001
# API docs:  http://localhost:8000/docs
```

### Service Ports (Local)

| Service              | Port | Description                    |
|----------------------|------|--------------------------------|
| Frontend             | 3000 | Chat UI (nginx)                |
| Orchestrator         | 8000 | User-facing API                |
| Statistics Agent     | 8001 | Stats computation              |
| Visualization Agent  | 8002 | Chart generation               |
| Query Agent (MCP)    | 8003 | Database access via MCP        |
| OTel Collector       | 4317 | OTLP gRPC receiver             |
| Grafana              | 3001 | Trace visualization            |

## Deploy to OpenShift

### Prerequisites

- `oc` CLI authenticated to an OpenShift cluster
- Access to push images to the internal registry
- Namespace `user-cclyburn` (the manifests are Deployments in that namespace)

### Steps

```bash
# Manifests target namespace user-cclyburn. Replace that name in the YAML
# before applying them to a different project.
oc project user-cclyburn

# Build and push images. Run from data-agents/.
# Agent images use the component directory as context. The database image
# must use the repo root so it can copy data/buildstock.csv and the parquet.
REGISTRY=$(oc get route default-route -n openshift-image-registry -o jsonpath='{.spec.host}')
docker login -u $(oc whoami) -p $(oc whoami -t) $REGISTRY

for component in orchestrator statistics-agent visualization-agent query-agent frontend; do
  docker build -t $REGISTRY/user-cclyburn/$component:latest -f $component/Containerfile $component/
  docker push $REGISTRY/user-cclyburn/$component:latest
done
docker build -t $REGISTRY/user-cclyburn/database:latest -f database/Containerfile .
docker push $REGISTRY/user-cclyburn/database:latest

# 3. Create the secret from the placeholder manifest, then set the real key
#    out of band. Do not commit the key.
oc apply -f deploy/openshift/secrets.yaml
oc set data secret/agent-secrets --from-literal=LLM_API_KEY=<your-api-key>

# 4. Apply all manifests
oc apply -f deploy/openshift/configmaps.yaml
oc apply -f deploy/openshift/sqlite-deployment.yaml
oc apply -f deploy/openshift/otel-collector.yaml
oc apply -f deploy/openshift/grafana.yaml
oc apply -f deploy/openshift/query-agent-ksvc.yaml
oc apply -f deploy/openshift/stats-agent-ksvc.yaml
oc apply -f deploy/openshift/viz-agent-ksvc.yaml
oc apply -f deploy/openshift/orchestrator.yaml
oc apply -f deploy/openshift/frontend.yaml

# 5. Get the frontend URL
oc get route data-agents-ui -o jsonpath='{.spec.host}'
```

## Environment Variables

| Variable                       | Required | Default                          | Description                              |
|--------------------------------|----------|----------------------------------|------------------------------------------|
| `LLM_API_KEY`                  | Yes      | -                                | API key for the OCE v2 endpoint. Local `.env` or OpenShift secret only. |
| `LLM_API_BASE`                | No       | `https://maas-rhdp.apps.maas.redhatworkshops.io/v1` | OpenAI-compatible LLM endpoint URL |
| `LLM_MODEL`                   | No       | `gpt-oss-120b`                  | Model name to use                        |
| `LLM_MAX_TOKENS`              | No       | `8192`                           | Completion budget, including gpt-oss reasoning tokens |
| `LLM_REASONING_EFFORT`        | No       | unset                            | Optional `low`, `medium`, or `high`      |
| `MCP_AUTH_TOKEN`               | No       | `demo-token-2024`                | Shared bearer token for MCP auth         |
| `OTEL_ENABLED`                 | No       | `true`                           | Enable/disable OpenTelemetry tracing     |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | No       | `http://otel-collector:4317`     | OTel collector endpoint                  |
| `SQLITE_DB_PATH`              | No       | `/data/residential_energy.db`    | Path to the SQLite database file         |
| `GRAFANA_URL`                  | No       | `http://localhost:3001`          | Grafana URL shown in the frontend        |

## Data

The database image runs `database/load_resstock.py`. It loads NREL ResStock baseline
output into SQLite: 14,217 North Carolina homes, no upgrades applied. Source files are
`data/buildstock.csv` and `data/results_up00.parquet`. See `data/DATA_DICTIONARY.md`.

Two tables, joined on `building_id`:

- **buildings** — one row per home. Characteristics include county, climate zone
  (North-Central or South-Central), vintage, building type, floor area, occupants,
  heating fuel, water heater fuel, HVAC type, and area median income.
- **results** — one row per home. Fifteen annual energy metrics, all in MBtu
  (site energy, fuel totals, and end uses such as heating, cooling, hot water, and lighting).
  A value of 0.0 means the home does not use that fuel. It is not missing data.

There is no cost column and no upgrade scenario. `database/init_db.py` is an old
synthetic generator and is not what the container runs.

## Example Queries

The UI groups prompts the same way as the talk: building stock, occupants, fuel use,
end use, and economics. Start with:

1. *"What kind of buildings are these?"*
2. *"Who lives in these homes?"*
3. *"What fuels do these homes use?"*
4. *"Where does the energy actually go?"*
5. *"How much does this cost?"*

## Observability

Every agent-to-agent call is traced with OpenTelemetry. Click the **Traces** button in the
UI header to open Grafana, where you can:

- View trace waterfalls showing the full path from user question to database query and back
- See latency breakdowns per agent
- Inspect SQL queries generated by the Query Agent
- Track token usage via custom span attributes

## Project Structure

```
data-agents/
├── orchestrator/           # User-facing agent (FastAPI + SSE)
├── statistics-agent/       # Statistics sub-agent (FastAPI)
├── visualization-agent/    # Visualization sub-agent (FastAPI + matplotlib)
├── query-agent/            # MCP server for database access (FastMCP)
├── database/               # SQLite init container
├── frontend/               # Chat UI (HTML/JS/CSS + nginx)
├── grafana/                # Grafana provisioning configs
├── otel-collector/         # OpenTelemetry Collector config
├── deploy/
│   ├── local/              # docker-compose.yaml
│   └── openshift/          # OpenShift Deployment manifests
├── data/                   # Database files (mount point)
├── .env.example            # Environment variable template
└── README.md
```

## Tech Stack

| Component              | Technology                                       |
|------------------------|--------------------------------------------------|
| Container platform     | OpenShift Deployments                             |
| LLM inference          | OCE v2, model `gpt-oss-120b` (OpenAI-compatible) |
| Orchestrator           | Python / FastAPI                                 |
| Sub-agents             | Python / FastAPI (stats, viz) + FastMCP (query)  |
| Database               | SQLite (containerized, pre-loaded)               |
| Observability          | OpenTelemetry + Grafana Tempo + Grafana          |
| Frontend               | HTML / JS / CSS (nginx)                          |
| Inter-agent protocol   | MCP (Model Context Protocol) over HTTP           |
