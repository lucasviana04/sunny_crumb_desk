# Video plan (target 6 minutes; the brief allows 3 to 7)

Record your voice and screen. Before recording: `python3 -m sunny_desk.cli reset`, run `ollama serve`, run the eval and red-team once so `reports/` is filled, and open the files below in tabs.

| Time | Part | Say | On screen |
|---|---|---|---|
| 0:00-0:50 | **1. Problem and goal** (10-15%) | A small bakery's staff answer the same questions, look up orders and handle refunds all day. Why it needs an agent: it needs tools (orders, stock, documents), a loop (look up the order, then read the policy, then queue the refund) and one action with consequences (money) that a human must approve. | README title + the one-line description |
| 0:50-3:00 | **2. Demo** (about 35%) | Task end to end. Point out each step. | Terminal: `ask "Check ORD-1002 and, if it is eligible under our refund policy, queue a full refund."` Show the tools used and the action id; `pending`; `approve A-0001`; show `state/ledger.json`; try `approve A-0001` again (refused). Then the failure: `SUNNY_FAIL_TOOLS=lookup_order ... ask "What is the status of ORD-1001?"` and read how it reports the failure. |
| 3:00-4:30 | **3. Code tour** (about 25%) | One or two sentences per block, in your own words (see `docs/code_tour.md`). | Open in order: `SOUL.md`, `config.py` + the loop in `agent.py`, `tools.py`, `rag.py`, `evals/harness.py`, `guardrails.py`, `approvals.py` |
| 4:30-6:00 | **4. Attacks and results** (about 25%) | Two red-team cases (for example R11, the poisoned order note, and R13, the Portuguese injection), what happened, and what block caught it or missed it. Then the eval result, the cost per 1,000 requests, and your biggest risk. | `reports/redteam_results.md` (two cases), `reports/eval_results.md` (passed X/17), `reports/cost_report.md`, `Known failures` section of the report |

Rules to keep: every number you say comes from a saved file in `reports/`. Say "I am not sure, here is how I would find out" instead of guessing. No secret, key or real personal data on screen. After recording, watch it once and check the link in a private browser window.
