import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agents.llm import get_llm  # noqa: E402
from src.agents.scenario_agent import DEFAULT_SCENARIOS  # noqa: E402
from src.agents.stress_agent import DEFAULT_EVENTS, DEFAULT_SHOCKS  # noqa: E402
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


def parse_scenario_shock(text):
    sc = parse_scenario(text)
    return {"name": sc["name"], "shocks": sc["changes"]}


def parse_event(text):
    """'Name|2008-09-12|2008-11-20'"""
    name, start, end = text.split("|")
    return {"name": name.strip(), "start": start.strip(), "end": end.strip()}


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
    ap.add_argument("--event", action="append", help='historic stress window, e.g. "Taper tantrum|2013-05-21|2013-06-24" (repeatable; replaces the defaults)')
    ap.add_argument("--shock", action="append", help='hypothetical shock, e.g. "Equity crash|SPY=-0.3,AGG=0.02" (repeatable; replaces the defaults)')
    ap.add_argument("--stress-start", default="2007-01-01", help="how far back to load prices for historic stress events")
    ap.add_argument("--horizon", type=int, default=5, help="days for the Student-t Monte Carlo VaR")
    ap.add_argument("--df", type=int, default=5, help="degrees of freedom for the Student-t distribution")
    ap.add_argument("--sims", type=int, default=200000)
    ap.add_argument("--clusters", help='map assets to risk clusters, e.g. "SPY=Growth,AGG=Defensive,GLD=Diversifiers"')
    ap.add_argument("--no-backtest", action="store_true", help="skip the walk-forward backtest")
    ap.add_argument("--cost-bps", type=float, default=5.0, help="backtest trading cost per unit traded, in basis points")
    ap.add_argument("--rebalance-days", type=int, default=21, help="backtest rebalance interval in trading days")
    ap.add_argument("--target-vol", type=float, default=0.08, help="annualised volatility target for the volatility-targeting rule")
    ap.add_argument("--ewma-lambda", type=float, default=0.94, help="EWMA decay for the volatility-targeting rule")
    ap.add_argument("--ema", default="50,200", help="fast,slow EMA spans for the trend filter")
    ap.add_argument("--llm", choices=["template", "claude"], default="template")
    ap.add_argument("--out", default="reports")
    a = ap.parse_args()
    cfg = {"weights": parse_weights(a.weights), "benchmark": a.benchmark.upper(),
           "start": a.start, "end": a.end, "prices_csv": a.prices, "profile": a.profile,
           "scenarios": [parse_scenario(x) for x in a.scenario] if a.scenario else DEFAULT_SCENARIOS,
           "events": [parse_event(x) for x in a.event] if a.event else DEFAULT_EVENTS,
           "shocks": [parse_scenario_shock(x) for x in a.shock] if a.shock else DEFAULT_SHOCKS,
           "clusters": {k.strip().upper(): v.strip() for k, v in (c.split("=") for c in a.clusters.split(","))} if a.clusters else None,
           "backtest": None if a.no_backtest else {"cost_bps": a.cost_bps, "rebalance_days": a.rebalance_days,
                                                   "target_vol": a.target_vol, "ewma_lambda": a.ewma_lambda,
                                                   "ema_fast": int(a.ema.split(",")[0]), "ema_slow": int(a.ema.split(",")[1])},
           "disable_backtest": a.no_backtest,
           "stress_start": a.stress_start, "horizon": a.horizon, "t_df": a.df, "n_sims": a.sims}
    state = run_pipeline(cfg, get_llm(a.llm), a.out)
    print(f"Wrote {a.out}/report.md, figures and run_log.json")
    for i in state.issues:
        print("Data issue:", i)


if __name__ == "__main__":
    main()
