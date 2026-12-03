"""Cost report from a SAVED run (no numbers are typed by hand).

    python3 -m evals.cost_report --cloud-model "<name>" --input-price <USD per 1M input tokens> \
        --output-price <USD per 1M output tokens> --price-date YYYY-MM-DD

Look the price up yourself on the provider's pricing page on the day you write the report, and
quote the model name and the date. Reads reports/eval_results.json, writes reports/cost_report.md.
"""
import argparse
import json
import math

from sunny_desk import config


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--results", default=str(config.REPORTS_DIR / "eval_results.json"))
    p.add_argument("--cloud-model", required=True)
    p.add_argument("--input-price", type=float, required=True, help="USD per 1M input tokens")
    p.add_argument("--output-price", type=float, required=True, help="USD per 1M output tokens")
    p.add_argument("--price-date", required=True, help="date you checked the price, YYYY-MM-DD")
    p.add_argument("--hardware", default="(write your Mac model, chip and RAM here)")
    a = p.parse_args()

    data = json.load(open(a.results, encoding="utf-8"))
    rows = [r for r in data["results"] if r["turns"] > 0]       # blocked requests never reach the model
    n_all = len(data["results"])
    if not rows:
        raise SystemExit("No case reached the model, so there are no token numbers to report.")

    avg_in = sum(r["prompt_tokens"] for r in rows) / len(rows)
    avg_out = sum(r["completion_tokens"] for r in rows) / len(rows)
    secs = sorted(r["seconds"] for r in rows)
    p95 = secs[min(len(secs) - 1, math.ceil(0.95 * len(secs)) - 1)]
    cloud_1000 = 1000 * (avg_in * a.input_price + avg_out * a.output_price) / 1_000_000

    meta = data["meta"]
    worst_by_budget = config.TOKEN_BUDGET - 1 + config.NUM_CTX    # last call starts below the budget, can use up to NUM_CTX
    worst_by_turns = config.MAX_TURNS * config.NUM_CTX
    worst = min(worst_by_budget, worst_by_turns)

    md = f"""# Cost report (from {a.results})

Run: {meta['date']}, model {meta['model']}, temperature {meta['temperature']}, hardware: {a.hardware}

## Measured (cases that reached the model: {len(rows)} of {n_all})
- Tokens per request: {avg_in:.0f} in / {avg_out:.0f} out (average)
- Wall-clock per request: {sum(secs)/len(secs):.1f} s average, {p95:.1f} s at the 95th percentile
- Local cost: $0

## Same tokens on a cloud model, per 1,000 requests
- Model: {a.cloud_model}; price: ${a.input_price}/1M input, ${a.output_price}/1M output; checked on {a.price_date}
- 1,000 x ({avg_in:.0f} in, {avg_out:.0f} out) = **${cloud_1000:.2f}**

## Worst case allowed by the limits (src: sunny_desk/config.py, enforced in sunny_desk/agent.py)
- TOKEN_BUDGET = {config.TOKEN_BUDGET} is checked before every model call; MAX_TURNS = {config.MAX_TURNS}; NUM_CTX = {config.NUM_CTX}
- A call that starts just under the budget can still use up to NUM_CTX tokens, so one request is bounded by
  min({config.TOKEN_BUDGET} - 1 + {config.NUM_CTX}, {config.MAX_TURNS} x {config.NUM_CTX}) = **{worst} tokens**
"""
    path = config.REPORTS_DIR / "cost_report.md"
    path.write_text(md, encoding="utf-8")
    print(md)
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
