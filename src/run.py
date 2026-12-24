import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agents.llm import get_llm  # noqa: E402
from src.agents.scenario_agent import DEFAULT_SCENARIOS  # noqa: E402
from src.pipeline import run_pipeline  # noqa: E402

DEFAULT_WEIGHTS = {"SPY": 0.35, "EFA": 0.15, "AGG": 0.25, "TLT": 0.10, "GLD": 0.05, "VNQ": 0.10}


def parse_weights(items):
    if not items:
        return DEFAULT_WEIGHTS
    w = {}
    for it in items:
        t, v = it.split("=")
        w[t.upper()] = float(v)
    return w


def parse_scenario(text):
    """'More equity|SPY=+0.10,AGG=-0.10' -> {'name':..., 'changes': {...}}"""
    name, changes = text.split("|")
    return {"name": name.strip(), "changes": {k.strip().upper(): float(v) for k, v in
                                              (c.split("=") for c in changes.split(","))}}


def main():
    ap = argparse.ArgumentParser(description="Multi-agent portfolio risk report")
    ap.add_argument("--weights", nargs="*", help="e.g. SPY=0.6 AGG=0.4 (default: a six-ETF multi-asset mix)")
    ap.add_argument("--benchmark", default="SPY")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--prices", default=None, help="CSV of adjusted close prices (Date index, ticker columns) instead of downloading")
    ap.add_argument("--profile", choices=["cautious", "balanced", "growth"], default="balanced",
                    help="illustrative client risk profile used for the volatility limit")
    ap.add_argument("--scenario", action="append", help='e.g. "More equity|SPY=+0.10,AGG=-0.10" (repeatable)')
    ap.add_argument("--llm", choices=["template", "claude"], default="template")
    ap.add_argument("--out", default="reports")
    a = ap.parse_args()
    cfg = {"weights": parse_weights(a.weights), "benchmark": a.benchmark.upper(),
           "start": a.start, "end": a.end, "prices_csv": a.prices, "profile": a.profile,
           "scenarios": [parse_scenario(x) for x in a.scenario] if a.scenario else DEFAULT_SCENARIOS}
    state = run_pipeline(cfg, get_llm(a.llm), a.out)
    print(f"Wrote {a.out}/report.md, figures and run_log.json")
    for i in state.issues:
        print("Data issue:", i)


if __name__ == "__main__":
    main()
