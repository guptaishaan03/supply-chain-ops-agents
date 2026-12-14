"""Measured backtest for the Predictions agent (W8).

Writes results/predictions_backtest.json — the only source for any
published W8 number. Usage: python evals/run_predictions_backtest.py
"""
from __future__ import annotations
import json, os, sys
sys.path.insert(0, "src")
from opsgraph.predictions import backtest, load_history

def main() -> int:
    result = backtest(load_history())
    out = os.path.join(os.path.dirname(__file__), "..", "results", "predictions_backtest.json")
    with open(os.path.normpath(out), "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))
    print(f"wrote {out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
