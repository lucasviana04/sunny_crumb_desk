"""Run the eval set:  python3 -m evals.run_eval   [--only E01 E07] [--model qwen2.5:7b]
Writes reports/eval_results.json and reports/eval_results.md"""
import argparse
import sys
from pathlib import Path

from evals.harness import run_suite

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--only", nargs="*")
    p.add_argument("--model")
    a = p.parse_args()
    sys.exit(run_suite(Path(__file__).parent / "eval_cases.json", "eval_results", a.only, a.model))
