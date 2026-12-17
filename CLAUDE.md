# C2AI — Agent Instructions

Multi-agent LLM system for natural language queries over residential electrification data.
PyData London, June 7 2026. Built by Andy Igdal and Cedric Clyburn (Red Hat).

## Repo layout

- `data-agents/` — the active project (all work happens here)
- `ai-virtual-agent-dev-EXAMPLE/` — Red Hat OpenShift AI quickstart that served as the starting template. Reference only — do not modify.
- `FRONTEND_STYLE_GUIDE.md` — Vercel/Geist design system spec for the frontend UI

## Architecture

Five services, all communicating via HTTP:

| Service | Port | Entry point | Role |
|---|---|---|---|
| Orchestrator | 8000 | `data-agents/orchestrator/app/main.py` | Receives NL question (POST /api/chat), decomposes into sub-tasks, dispatches to stats + viz agents, assembles final report via SSE |
| Statistics Agent | 8001 | `data-agents/statistics-agent/app/main.py` | Decides what stats to compute, calls query agent for data, returns JSON summary |
| Visualization Agent | 8002 | `data-agents/visualization-agent/app/main.py` | Decides what to plot, calls query agent for data, returns Chart.js-compatible data |
| Query Agent (MCP) | 8003 | `data-agents/query-agent/app/main.py` | FastMCP server; translates NL data requests to SQL, executes against SQLite, returns JSON |
| Frontend | 3000 | `data-agents/frontend/index.html` | Chat UI served by nginx; renders charts via Chart.js 4.x |

Observability: OpenTelemetry traces flow through an OTel Collector (gRPC :4317) to Grafana Tempo, visualized in Grafana (:3001).

Key invariant: sub-agents never touch SQLite directly. All data access goes through the query agent MCP server.

## Data model

ResStock baseline for North Carolina. Loaded by `database/load_resstock.py` from
`data/buildstock.csv` and `data/results_up00.parquet`. Dictionary: `data/DATA_DICTIONARY.md`.

Two tables joined on `building_id` (14,217 homes). No upgrade scenario and no cost column.
A metric value of 0.0 means that fuel or end use is unused.

| Table | Grain | Notes |
|---|---|---|
| buildings | one row per home | building_id plus state (always NC), county, vintage, vintage_acs, building_type, floor_area, stories, bedrooms, occupants, heating_fuel, water_heater_fuel, hvac_type, hvac_has_ducts, climate_zone (North-Central or South-Central), area_median_income, insulation_wall, insulation_ceiling |
| results | one row per home | 15 annual energy metrics in MBtu: energy_use_total, energy_use_net, four fuel totals, and end uses for heating, cooling, hot water, lighting, and fans |

`database/init_db.py` still knows the old monthly `upgrade` table. The container does not run it.

LLM defaults (overridable with env): model `gpt-oss-120b`, base URL `https://maas-rhdp.apps.maas.redhatworkshops.io/v1`. The API key belongs in `.env` or the OpenShift secret `agent-secrets`, never in git.

## Local development

```bash
cd data-agents
cp .env.example .env
# Set LLM_API_KEY in .env

cd deploy/local
docker compose up --build

# Frontend:  http://localhost:3000
# API docs:  http://localhost:8000/docs
# Grafana:   http://localhost:3001
```

## Where agent behavior is defined

All agent intelligence lives in four system prompt strings — no config files, no recipe system:

| Prompt | File | Line | What it controls |
|---|---|---|---|
| DECOMPOSE_PROMPT | orchestrator/app/orchestrator.py | 14 | How user questions are split into stats_task + viz_task |
| REPORT_PROMPT | orchestrator/app/orchestrator.py | 52 | How the final written report is framed |
| SYSTEM_PROMPT | statistics-agent/app/statistics.py | 10 | What statistics to compute and how to formulate data queries |
| SYSTEM_PROMPT | visualization-agent/app/visualize.py | 12 | What charts to produce (Chart.js spec format) |

The query agent router prompt is `TOOL_ROUTER_PROMPT` in `query-agent/app/tools.py`. It picks one of the validated tools below. It does not emit free-form SQL. Column definitions live in that same file, and the human-readable dictionary is `data/DATA_DICTIONARY.md`.

## Query agent MCP tools

FastMCP (streamable-http) exposes two tools:

| Tool | Purpose |
|---|---|
| query_data(description) | NL description -> LLM selects a validated tool -> parameterized SQL -> JSON |
| list_available_data() | Metric and characteristic names |

`query_data` dispatches to: describe_metric, metric_by_group, distribution, compare_metrics, building_stock_summary, describe_building_column, fuel_cost, list_available_data.

`fuel_cost` estimates an annual bill in USD from the four fuel totals. Demo rates, not a utility tariff: electricity $0.12/kWh, natural gas $1.10/therm, propane $2.50/gal, fuel oil $3.50/gal. There is still no cost column in SQLite.

## Frontend chart types

Chart.js 4.x plus `@sgratzl/chartjs-chart-boxplot`. `mapChartType` in `frontend/app.js` maps:
bar, line, doughnut, horizontalBar, grouped_bar, stacked_bar, boxplot, violin.

There is no histogram type. For distribution charts, request pre-binned data or a boxplot/violin from the query agent.

## Sharp edges

- OpenShift manifests hardcode namespace `user-cclyburn` and the internal image registry path for that project.
- `LLM_API_KEY` must stay in `data-agents/.env` (gitignored) or secret `agent-secrets`. `deploy/openshift/secrets.yaml` is a placeholder.
- gpt-oss spends completion budget on reasoning tokens. `LLM_MAX_TOKENS` defaults to 8192. Leave `LLM_REASONING_EFFORT` unset unless a live demo needs shorter answers.
- Images running in the cluster do not pick up Python changes until they are rebuilt and rolled out. Env vars (`LLM_API_BASE`, `LLM_MODEL`, `LLM_API_KEY`) apply on pod restart.
- `tests/` covers query tools, the MCP contract, and chart builders. It is not a full multi-agent integration suite.
