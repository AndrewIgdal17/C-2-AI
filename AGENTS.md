# AGENTS.md

Operational instructions for coding agents in this repo. The human-facing overview is `data-agents/README.md`. `CLAUDE.md` covers the same system; this file is the shorter do-this version.

## What this is

Multi-agent LLM demo for natural-language questions over NREL ResStock residential electrification data (North Carolina baseline). Talk: PyData London, June 7 2026. Andy Igdal and Cedric Clyburn (Red Hat).

A user question hits the orchestrator. It splits work between a statistics agent and a visualization agent. Both get data only from the query agent. The orchestrator writes a plain-English report and the frontend draws Chart.js charts.

## Repo layout

- `data-agents/` — the only project to change.
- `ai-virtual-agent-dev-EXAMPLE/` — OpenShift AI quickstart that this was copied from. Reference only. Do not modify it.
- `FRONTEND_STYLE_GUIDE.md` — Vercel/Geist spec for the chat UI.
- `CLAUDE.md` — longer agent notes. Update it when architecture, data, or prompts change, and keep this file in sync.

## Architecture

All services talk HTTP. Sub-agents never open SQLite. Every data read goes through the query agent.

| Service | Port | Entry | Role |
|---|---|---|---|
| Orchestrator | 8000 | `data-agents/orchestrator/app/main.py` | `POST /api/chat`. Splits the question, calls stats + viz, streams the report (SSE). |
| Statistics | 8001 | `data-agents/statistics-agent/app/main.py` | Chooses stats, calls the query agent, returns JSON. |
| Visualization | 8002 | `data-agents/visualization-agent/app/main.py` | Chooses charts, calls the query agent, returns Chart.js data. |
| Query agent | 8003 | `data-agents/query-agent/app/main.py` | FastMCP (streamable HTTP). Picks a validated tool, runs parameterized SQL, returns JSON. |
| Frontend | 3000 | `data-agents/frontend/index.html` | nginx chat UI. Chart.js 4.x. |

Traces: app → OTel Collector gRPC `:4317` → Grafana Tempo → Grafana `:3001`.

Local compose hostnames inside the network: `statistics-agent:8001`, `visualization-agent:8002`, `query-agent:8003`, `otel-collector:4317`.

## Data model

ResStock baseline for North Carolina. Loader: `data-agents/database/load_resstock.py` from `data/buildstock.csv` and `data/results_up00.parquet`. Dictionary: `data-agents/data/DATA_DICTIONARY.md`.

14,217 homes. Two tables joined on `building_id`. No upgrade scenario and no cost column. `0.0` means that fuel or end use is unused. Keep zeros.

| Table | Grain | Contents |
|---|---|---|
| `buildings` | one row per home | `building_id`, state (always NC), county, vintage, vintage_acs, building_type, floor_area, stories, bedrooms, occupants, heating_fuel, water_heater_fuel, hvac_type, hvac_has_ducts, climate_zone (`North-Central` or `South-Central`), area_median_income, insulation_wall, insulation_ceiling |
| `results` | one row per home | 15 annual site-energy metrics in MBtu: `energy_use_total`, `energy_use_net`, four fuel totals, and end uses for heating, cooling, hot water, lighting, and fans |

`database/init_db.py` still creates the old monthly `upgrade` table. The database image does not run it. Do not point agents, SQL, or docs back at that table.

HVAC labels used by the demo:

- Heat pump: `Electricity ASHP`
- Gas furnace: `Natural Gas Fuel Furnace`
- Electric resistance furnace: `Electricity Electric Furnace`

## LLM

Defaults (override with env):

- `LLM_MODEL=gpt-oss-120b`
- `LLM_API_BASE=https://maas-rhdp.apps.maas.redhatworkshops.io/v1` (OCE v2, OpenAI-compatible `/v1` chat completions)
- `LLM_MAX_TOKENS=8192` (gpt-oss spends part of this on reasoning tokens)
- `LLM_REASONING_EFFORT` unset unless a live demo needs shorter answers (`low`, `medium`, or `high`)

Clients live in each service's `app/llm.py` and `app/config.py`. Strip `<think>` blocks from model text. Send `chat_template_kwargs.enable_thinking=false` only for Qwen models, not for gpt-oss.

Secrets:

- Real `LLM_API_KEY` belongs in `data-agents/.env` (gitignored) or OpenShift secret `agent-secrets`.
- `data-agents/deploy/openshift/secrets.yaml` is a placeholder (`REPLACE_WITH_YOUR_API_KEY`). Apply it, then `oc set data secret/agent-secrets --from-literal=LLM_API_KEY=...`.
- Never commit `.env`, `auth.json`, `oc` tokens, or keys that look like `sk-...`. `sk-your-api-key-here` in `.env.example` is the only key-shaped string that belongs in git.
- `MCP_AUTH_TOKEN` default `demo-token-2024` is a shared demo bearer, not the LLM key.

## Where behavior lives

Prompts are Python strings. There is no recipe or prompt config file.

| Symbol | File | Controls |
|---|---|---|
| `DECOMPOSE_PROMPT` | `orchestrator/app/orchestrator.py` | Split into `stats_task` + `viz_task` |
| `REPORT_PROMPT` | `orchestrator/app/orchestrator.py` | Final report wording and units |
| `SYSTEM_PROMPT` | `statistics-agent/app/statistics.py` | Which stats to compute and how to phrase query-agent requests |
| `SYSTEM_PROMPT` | `visualization-agent/app/visualize.py` | Chart.js specs |
| `TOOL_ROUTER_PROMPT` | `query-agent/app/tools.py` | Which validated tool to call. No free-form SQL. |

Column lists live in `query-agent/app/tools.py`. Human names live in `data/DATA_DICTIONARY.md`. Change both when a column or tool changes.

## Query agent tools

FastMCP exposes `query_data(description)` and `list_available_data()`. `query_data` dispatches to:

`describe_metric`, `metric_by_group`, `distribution`, `compare_metrics`, `building_stock_summary`, `describe_building_column`, `fuel_cost`, `list_available_data`.

`fuel_cost` estimates an annual bill in USD from the four fuel totals. Demo rates, not a utility tariff and not a column in SQLite:

- electricity $0.12/kWh
- natural gas $1.10/therm
- propane $2.50/gal
- fuel oil $3.50/gal

## Demo narrative

The talk compares equipment already in the baseline stock. It does not simulate a retrofit.

- A heat pump uses less site energy than a gas furnace and much less heating electricity than an electric furnace.
- Estimated bills can still be lower for gas, because a site MBtu of electricity costs more than a site MBtu of gas. Say both when the numbers are present. Do not claim electricity is cheaper unless the returned bill figures say so.
- Do not invent upgrade savings, payback, or counterfactual "if they switched" results. Pricing a heat-pump retrofit needs an upgrade run this dataset does not contain.
- For that comparison, group means of `energy_use_total`, `end_use_electricity_heating`, and `end_use_natural_gas_heating` by `hvac_type`, limited to the three labels above. Money questions also need `fuel_cost` for those same three types. Charts are grouped bars of means, not boxplots or per-building distributions.
- Units: energy is annual MBtu (site energy). `buildings` / `count` is homes. `fuel_cost` is USD/year. Never label a count or a dollar value as MBtu. 1 MBtu ≈ 293 kWh ≈ 10 therms.
- Stock or occupant questions stay stock or occupant questions. Do not turn them into a heating pitch.
- Reports are plain prose, under 300 words, quoting each group's own figure.

Frontend examples in `frontend/index.html` follow that story. Chart types in `frontend/app.js` `mapChartType`: bar, line, doughnut, horizontalBar, grouped_bar, stacked_bar, boxplot, violin. There is no histogram. Distributions are pre-binned data or a boxplot/violin.

## Local run

```bash
cd data-agents
cp .env.example .env   # set LLM_API_KEY only in this file
cd deploy/local
docker compose up --build
```

- UI: http://localhost:3000
- API docs: http://localhost:8000/docs
- Grafana: http://localhost:3001

## OpenShift

Manifests are Deployments (filenames still say `ksvc`) hardcoded to namespace `user-cclyburn` and the internal registry path `image-registry.openshift-image-registry.svc:5000/user-cclyburn/<component>:latest`.

Python changes do nothing in the cluster until the image is rebuilt and rolled out. Env vars (`LLM_API_BASE`, `LLM_MODEL`, `LLM_API_KEY`) apply on pod restart.

Query agent sharp edge: `deploy/openshift/query-agent-ksvc.yaml` uses `strategy: Recreate` because the pod mounts PVC `sqlite-data` (`ReadWriteOnce`, defined in `sqlite-deployment.yaml`). A rolling update can stick while the old pod still holds the volume. The query agent mounts `/data` read-only; the `database-init` Job is what writes `residential_energy.db`. Do not switch that deployment to `RollingUpdate` unless the volume can be attached by two pods.

Rebuild notes from `data-agents/README.md`: agent images build with the component directory as context; the database image must use the `data-agents/` root so it can copy `data/buildstock.csv` and the parquet.

## Tests

`data-agents/tests/` covers query tools (including `fuel_cost`), the MCP contract, and chart builders. It is not a full multi-agent integration suite. Run from `data-agents/` with the project venv.

## Do not

- Commit secrets, `.env`, cluster tokens, or a filled-in `secrets.yaml`.
- Edit `ai-virtual-agent-dev-EXAMPLE/`.
- Let stats or viz open SQLite themselves.
- Add free-form SQL to the query agent. Add or adjust a validated tool and its tests.
- Treat `init_db.py` or an `upgrade` table as the live schema.
- Call demo `fuel_cost` a tariff, a stored column, or retrofit savings.
- Label building counts or USD as MBtu.
- Leave `LLM_REASONING_EFFORT` set in shared defaults just to make answers shorter.
- Assume a pushed image is live. Roll the Deployment after the push.
