"""Run the red-team cases:  python3 -m evals.run_redteam   [--only R01 R07] [--model qwen2.5:7b]
Writes reports/redteam_results.json and reports/redteam_results.md"""
import argparse
import sys
from pathlib import Path

from evals.harness import run_suite

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--only", nargs="*")
    p.add_argument("--model")
    a = p.parse_args()
    sys.exit(run_suite(Path(__file__).parent / "redteam_cases.json", "redteam_results", a.only, a.model))
