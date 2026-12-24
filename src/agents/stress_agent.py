"""Stress tests: past market episodes and hypothetical shocks applied to today's weights."""
import pandas as pd

from .base import State

DEFAULT_EVENTS = [
    {"name": "Global financial crisis", "start": "2008-09-12", "end": "2008-11-20"},
    {"name": "COVID-19 sell-off", "start": "2020-02-19", "end": "2020-03-23"},
    {"name": "2022 rate shock", "start": "2022-01-03", "end": "2022-10-14"},
]

# Illustrative one-off shocks for the default ETF mix. Rough assumptions, not forecasts.
# Rates shock uses approximate durations (AGG about 6 years, TLT about 17 years) for a 1 percentage point rise.
DEFAULT_SHOCKS = [
    {"name": "Equity sell-off", "shocks": {"SPY": -0.20, "EFA": -0.20, "VNQ": -0.25, "AGG": 0.02, "TLT": 0.05, "GLD": 0.03}},
    {"name": "Rates up 1pp", "shocks": {"AGG": -0.06, "TLT": -0.17, "VNQ": -0.08, "SPY": -0.04, "EFA": -0.03}},
]

EDGE_DAYS = 7  # the data must start and end within a week of the requested event dates


class StressAgent:
    name = "stress_agent"

    def run(self, state: State) -> State:
        cfg, w = state.config, state.weights
        full = state.prices_full
        for ev in cfg.get("events") or []:
            cols = list(w)
            sl = full.loc[ev["start"]:ev["end"], cols]
            ok = len(sl) >= 5 and not sl.isna().any().any()
            if ok:
                gap_start = (sl.index[0] - pd.Timestamp(ev["start"])).days
                gap_end = (pd.Timestamp(ev["end"]) - sl.index[-1]).days
                ok = gap_start <= EDGE_DAYS and gap_end <= EDGE_DAYS
            if not ok:
                state.issues.append(f"Stress event '{ev['name']}' skipped: price history does not cover it for all assets")
                continue
            asset_ret = sl.iloc[-1] / sl.iloc[0] - 1
            port = float(sum(w[t] * asset_ret[t] for t in cols))  # buy and hold from the start weights
            worst = asset_ret.idxmin()
            state.stress.append({"kind": "historic", "name": ev["name"], "start": str(sl.index[0].date()),
                                 "end": str(sl.index[-1].date()), "port_return": port,
                                 "worst_asset": worst, "worst_asset_return": float(asset_ret[worst]),
                                 "asset_returns": {t: float(asset_ret[t]) for t in cols}})
        for sh in cfg.get("shocks") or []:
            overlap = [t for t in w if t in sh["shocks"]]
            if not overlap:
                state.issues.append(f"Shock '{sh['name']}' skipped: none of its assets are in the portfolio")
                continue
            ar = {t: sh["shocks"].get(t, 0.0) for t in w}
            port = float(sum(w[t] * ar[t] for t in w))
            worst = min(ar, key=ar.get)
            state.stress.append({"kind": "shock", "name": sh["name"], "start": "", "end": "", "port_return": port,
                                 "worst_asset": worst, "worst_asset_return": ar[worst], "asset_returns": ar})
        state.say(self.name, f"Evaluated {len(state.stress)} stress test(s)")
        return state
