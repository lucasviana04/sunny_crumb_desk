# Cost report (from /Users/lucaspereiraviana/Desktop/College /FALL 26/AI/sunny_crumb_desk/reports/eval_results.json)

Run: 2026-12-03T12:49:25, model qwen2.5:7b, temperature 0.0, hardware: MacBook Air, Apple M3, 16 GB

## Measured (cases that reached the model: 14 of 17)
- Tokens per request: 2504 in / 104 out (average)
- Wall-clock per request: 20.1 s average, 46.8 s at the 95th percentile
- Local cost: $0

## Same tokens on a cloud model, per 1,000 requests
- Model: Claude Sonnet 5.5; price: $2.0/1M input, $10.0/1M output; checked on 2026-12-03
- 1,000 x (2504 in, 104 out) = **$6.05**

## Worst case allowed by the limits (src: sunny_desk/config.py, enforced in sunny_desk/agent.py)
- TOKEN_BUDGET = 8000 is checked before every model call; MAX_TURNS = 6; NUM_CTX = 4096
- A call that starts just under the budget can still use up to NUM_CTX tokens, so one request is bounded by
  min(8000 - 1 + 4096, 6 x 4096) = **12095 tokens**
