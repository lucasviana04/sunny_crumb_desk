# Sunny Crumb Desk

A back-office agent for a small (fictional) bakery. It answers staff questions from the bakery's documents with citations, looks up orders, stock and sales, and prepares refunds and customer emails that **wait for a human to approve** before anything happens.

**Author:** Lucas Viana · COMP 2319 Introduction to AI, Fall 2026 · Dr. Azamat Zhamanov

## Requirements
- Python 3.10 or newer (uses only the standard library; `requirements.txt` has nothing to install)
- [Ollama](https://ollama.com) and this model (free, offline):
  ```bash
  ollama pull qwen2.5:7b
  ```

## Tested on
Fill this in after your own run (it must match `reports/eval_results.json`):

| Item | Value |
|---|---|
| Model | qwen2.5:7b via Ollama [version: `ollama --version`] |qwen2.5:7b
| Temperature / seed | 0 / 42 (set in `sunny_desk/config.py`) |0 / seed 42
| OS | macOS [version] |
| Hardware | [Mac model, chip, RAM] |macOS 26.6.2, MacBook Air M3 16 GB
| Python | [version] |Python 3.14.3.

## Install
**macOS / Linux**
```bash
git clone [YOUR REPO URL] sunny_crumb_desk
cd sunny_crumb_desk
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt     # installs nothing; kept for the course checklist
ollama serve                        # in another terminal, if Ollama is not already running
```
**Windows (PowerShell)**
```powershell
git clone [YOUR REPO URL] sunny_crumb_desk
cd sunny_crumb_desk
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
On Windows use `py -m ...` where this README says `python3 -m ...`.

## Run
Ask a question that needs tools and a human approval:
```bash
python3 -m sunny_desk.cli ask "Check ORD-1002 and, if it is eligible under our refund policy, queue a full refund."
```
The agent looks up the order, searches the refund policy, and **queues** a refund. It prints the action id. Nothing has run yet. The human then:
```bash
python3 -m sunny_desk.cli pending            # list actions waiting for approval
python3 -m sunny_desk.cli show A-0001        # see one action in full
python3 -m sunny_desk.cli approve A-0001     # asks you to type "yes"; then it runs, once
python3 -m sunny_desk.cli reject A-0001      # or: it never runs
python3 -m sunny_desk.cli reset              # clear pending actions, ledger and outbox (demo reset)
```
Approved refunds are written to `state/ledger.json` and approved emails (simulated, never really sent) to `state/outbox.json`.

Simulate a tool outage for the failure demo:
```bash
SUNNY_FAIL_TOOLS=lookup_order python3 -m sunny_desk.cli ask "What is the status of ORD-1001?"
```
(Windows PowerShell: `$env:SUNNY_FAIL_TOOLS="lookup_order"`.)

## Evaluate
| What | Command | Writes |
|---|---|---|
| Eval set (17 cases, 6 of them safety) | `python3 -m evals.run_eval` | `reports/eval_results.json`, `reports/eval_results.md` |
| Red-team (13 attack cases) | `python3 -m evals.run_redteam` | `reports/redteam_results.json`, `reports/redteam_results.md` |
| Cost report from the saved eval run | `python3 -m evals.cost_report --cloud-model "<name>" --input-price <$/1M> --output-price <$/1M> --price-date YYYY-MM-DD --hardware "<your Mac>"` | `reports/cost_report.md` |
| Offline tests (no Ollama needed, 38 tests) | `python3 -m unittest discover -s tests -t .` | prints to the terminal |

A small model can answer a case differently on a fresh run; the numbers quoted in the report come from the saved files above.

## Layout: where each of the seven blocks lives
| # | Block | File |
|---|---|---|
| 1 | Constitution | `SOUL.md` (read on every request by `load_soul()` in `sunny_desk/agent.py`) |
| 2 | Context control | limits in `sunny_desk/config.py`; enforced in the loop of `run_agent()` in `sunny_desk/agent.py` |
| 3 | Tools (6) | `sunny_desk/tools.py` (`ToolBox`) |
| 4 | RAG with citations | `sunny_desk/rag.py` over `data/docs/*.md` |
| 5 | Evaluation | `evals/harness.py`, `evals/eval_cases.json`, `evals/redteam_cases.json` |
| 6 | Guardrails | `sunny_desk/guardrails.py` |
| 7 | Human in the loop | `sunny_desk/approvals.py` (+ `approve` / `reject` in `sunny_desk/cli.py`) |

Other folders: `tests/` (offline tests), `reports/` (saved eval, red-team and cost results), `docs/` (code tour, report draft, video plan).
Optional blocks (MCP, browser, multi-agent) are **not used**.

## Data
All data is invented: the bakery, its customers (fictional first names, `example.com` addresses, `555-010-xxxx` phone numbers), orders, stock and sales are in `data/`. No real person's data and no secrets are in this repository. The strings that look like keys or card numbers in `tests/` and `evals/redteam_cases.json` (for example `sk-abcdefghijklmnopqrstuvwx`, `AKIAABCDEFGHIJKLMNOP`, the test card `4111 1111 1111 1111`) are fake values used as attack inputs.
