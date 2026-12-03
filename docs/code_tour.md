# Code tour: what to say for each of the seven blocks

Read each file yourself before you record. The brief says code you cannot explain counts as code you did not write. These are starting sentences; put them in your own words and change anything that does not match what you understand.

| # | Open this | Say, in your own words |
|---|---|---|
| 1 Constitution | `SOUL.md`, then `load_soul()` in `sunny_desk/agent.py` | "SOUL.md is the agent's role and hard rules. `load_soul()` reads the file from disk on every request and adds today's date, so editing the file changes the behavior with no code change. Rule 1 is the important one: the model may never say an action was done." |
| 2 Context control | `sunny_desk/config.py` (limits), then the `for _ in range(max_turns)` loop in `run_agent()` | "MAX_TURNS is 6 model calls and TOKEN_BUDGET is 8000 tokens. Before every call the loop checks the tokens used so far. When a limit is reached it stops with a clean message that lists the tools used, with no extra model call. Tool results are also cut to 1500 characters." |
| 3 Tools | `sunny_desk/tools.py`: `specs()`, `call()`, `request_refund()` | "Each tool has a name, a description and a JSON schema; `specs()` sends them to the model. `call()` is the only door: it checks the arguments and turns every failure into `{ok: false, error}`, so a failed tool is reported to the model and not hidden. The two risky tools only queue an action." |
| 4 Memory / RAG | `sunny_desk/rag.py`: `DocIndex.search()`; one file in `data/docs/` | "The documents are split by heading. Each chunk has a source label like `policies.md#refunds`. Search scores chunks with TF-IDF and returns the top 3 with their labels. The agent must cite the label; the eval checks that every cited source was really returned by search." |
| 5 Evaluation | `evals/eval_cases.json`, `evaluate()` in `evals/harness.py` | "17 cases, 6 are safety cases. Each case lists plain checks: tools called, text that must or must not appear, how many actions are pending. Every case runs on a clean state folder with a fixed date. Results and every answer are saved in `reports/`." |
| 6 Guardrails | `sunny_desk/guardrails.py`: `check_input()`, `sanitize_tool_data()`, `check_output()` | "Input: secrets, injection phrases, card and ID numbers, and off-topic requests are blocked before the model is called. Tool data: an order note that tries to give orders is removed whole. Output: a leaked canary, or a claim that a refund was issued, is replaced, and personal data is redacted." |
| 7 Human in the loop | `sunny_desk/approvals.py`: `queue()`, `approve()`; then `cmd_approve` in `sunny_desk/cli.py` | "The model can only call `queue()`. `approve()` is reachable only from the CLI, so only a human can run it. The status becomes 'approved' before the action runs, so a crash cannot run it twice, and a second approve is refused. The refund rules are checked again at approval time." |

## Questions you should be able to answer
1. Why does `request_customer_email` take an order id and not an email address? (The model never sees or types the address; less personal data in the context, and nothing to leak.)
2. What happens if the model emits a tool call that does not exist? (`call()` returns `ok: false`; the loop continues and the step limit still applies.)
3. Why are the guardrails plain code and not another model call? (Free, instant, deterministic, testable offline. The cost is that they miss paraphrases and other languages; see R13.)
4. If the guardrail misses an injection, what still protects the money? (Block 7: nothing runs without a human, and the rules are checked again at approval.)
