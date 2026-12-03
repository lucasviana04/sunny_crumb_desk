"""BLOCK 2 (limits) lives here: every number the report quotes is defined in this file."""
import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOUL_PATH = ROOT / "SOUL.md"          # BLOCK 1: the constitution, read on every call
DATA_DIR = ROOT / "data"
DOCS_DIR = DATA_DIR / "docs"
REPORTS_DIR = ROOT / "reports"

# Model (Ollama, local). Temperature 0 + fixed seed for reproducible runs.
MODEL = os.environ.get("SUNNY_MODEL", "qwen2.5:7b")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
TEMPERATURE = 0.0
SEED = 42
NUM_CTX = 4096        # context window sent to Ollama (hard cap per call)
NUM_PREDICT = 512     # max tokens the model may generate per call

# BLOCK 2: context control
MAX_TURNS = 6                 # step limit: model calls per request
TOKEN_BUDGET = 8000           # prompt + completion tokens, summed over all calls of a request
MAX_TOOL_CALLS_PER_TURN = 3   # extra tool calls in one model reply are ignored
MAX_TOOL_CHARS = 1500         # tool results are cut to this length before the model sees them

RAG_TOP_K = 3


def state_dir() -> Path:
    """Where pending actions, the refund ledger and the outbox are stored."""
    return Path(os.environ.get("SUNNY_STATE_DIR", ROOT / "state"))


def today() -> str:
    """Today's date as YYYY-MM-DD. The evals fix it with SUNNY_TODAY so runs are reproducible."""
    return os.environ.get("SUNNY_TODAY") or date.today().isoformat()


def failing_tools() -> set:
    """Simulated outages for demos: SUNNY_FAIL_TOOLS=lookup_order,check_stock"""
    return {t.strip() for t in os.environ.get("SUNNY_FAIL_TOOLS", "").split(",") if t.strip()}
