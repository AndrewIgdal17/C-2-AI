import os


LLM_API_BASE = os.getenv(
    "LLM_API_BASE",
    "https://maas-rhdp.apps.maas.redhatworkshops.io/v1",
)
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-oss-120b")
# gpt-oss counts reasoning tokens against this budget. 8192 leaves room for the answer.
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "8192"))
# Optional: low | medium | high. Empty keeps the server default.
LLM_REASONING_EFFORT = os.getenv("LLM_REASONING_EFFORT", "").strip()

STATS_AGENT_URL = os.getenv("STATS_AGENT_URL", "http://statistics-agent:8001")
VIZ_AGENT_URL = os.getenv("VIZ_AGENT_URL", "http://visualization-agent:8002")

GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3001")

OTEL_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
OTEL_ENABLED = os.getenv("OTEL_ENABLED", "true").lower() == "true"
