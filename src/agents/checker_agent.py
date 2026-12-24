import re

import numpy as np

from . import reference as ref
from .. import riskmetrics as rm
from .base import State

BANNED_WORDS = ["buy", "sell", "recommend", "should invest", "guarantee", "will outperform"]
TOL = 1e-6


class CheckerAgent:
    """Independent reviewer. Never trusts the other agents' numbers or prose."""

    name = "checker_agent"

    # 1. data and numbers ---------------------------------------------------
    def check_data(self, state: State) -> list:
        problems = []
        r = state.returns
        if r.isna().any().any():
            problems.append("Returns contain missing values")
        big = (r.abs() > 0.25)
        for t in r.columns:
            n = int(big[t].sum())
            if n:
                problems.append(f"{t}: {n} daily moves above 25%, check for splits or bad ticks")
        stale = (r == 0).mean()
        for t in r.columns:
            if stale[t] > 0.2:
                problems.append(f"{t}: {stale[t]:.0%} of days with zero return, possible stale prices")
        if len(r) < 250:
            problems.append(f"Only {len(r)} return observations, less than one year")
        total = sum(state.weights.values())
        if abs(total - 1) > 1e-6:
            problems.append(f"Weights sum to {total:.4f}, not 1")
        return problems

    def check_numbers(self, state: State) -> list:
        """Recompute headline metrics with independent code and compare."""
        p = rm.portfolio_returns(state.returns, state.weights).values.tolist()
        s = state.summary
        pairs = {
            "ann_return": ref.ref_ann_return(p),
            "ann_vol": ref.ref_ann_vol(p),
            "max_drawdown": ref.ref_max_drawdown(p),
            "hist_var_95": ref.ref_hist_var(p, 0.95),
            "hist_var_99": ref.ref_hist_var(p, 0.99),
        }
        problems = []
        for k, v in pairs.items():
            if not np.isclose(s[k], v, atol=TOL, rtol=1e-6):
                problems.append(f"{k}: pipeline {s[k]:.6f} vs independent {v:.6f}")
        rc = state.assets["risk_share"].sum()
        if not np.isclose(rc, 1.0, atol=1e-6):
            problems.append(f"Risk contributions sum to {rc:.6f}, not 1")
        if s["hist_es_99"] < s["hist_var_99"] or s["hist_var_99"] < s["hist_var_95"]:
            problems.append("Risk measures are not ordered as expected (ES99 >= VaR99 >= VaR95)")
        return problems

    def check_scenarios(self, state: State) -> list:
        problems = []
        for sc in state.scenarios:
            tot = sum(sc["weights"].values())
            if abs(tot - 1) > 1e-6:
                problems.append(f"Scenario '{sc['name']}': weights sum to {tot:.4f}")
            if min(sc["weights"].values()) < -1e-9:
                problems.append(f"Scenario '{sc['name']}': negative weight")
            r = rm.portfolio_returns(state.returns, sc["weights"]).values.tolist()
            v = ref.ref_ann_vol(r)
            if not np.isclose(sc["ann_vol"], v, atol=TOL, rtol=1e-6):
                problems.append(f"Scenario '{sc['name']}': volatility {sc['ann_vol']:.6f} vs independent {v:.6f}")
            if sc["fits"] != (v <= state.profile["vol_limit"]):
                problems.append(f"Scenario '{sc['name']}': limit check disagrees with independent volatility")
        return problems

    def check_stress(self, state: State) -> list:
        problems = []
        w = state.weights
        for ev in state.stress:
            if ev["kind"] == "historic":
                total = 0.0
                for t, wt in w.items():
                    col = state.prices_full[t].loc[ev["start"]:ev["end"]]
                    total += wt * (float(col.iloc[-1]) / float(col.iloc[0]) - 1)
            else:
                total = sum(w[t] * ev["asset_returns"][t] for t in w)
            if not np.isclose(ev["port_return"], total, atol=1e-9):
                problems.append(f"Stress '{ev['name']}': {ev['port_return']:.6f} vs independent {total:.6f}")
        return problems

    def check_tail(self, state: State) -> list:
        """Monte Carlo Student-t VaR must agree with the closed form for a scaled t distribution."""
        from scipy import stats

        tl = state.tail
        r = state.returns
        w = np.array([state.weights[t] for t in r.columns])
        sigma = float(np.sqrt(w @ (r.cov().values * tl["horizon"]) @ w))
        scale = sigma * np.sqrt((tl["df"] - 2) / tl["df"])
        problems = []
        for k, lv in (("975", 0.975), ("99", 0.99)):
            exact = float(-stats.t.ppf(1 - lv, tl["df"]) * scale)
            got = tl[f"mc_t_var_{k}"]
            if abs(got - exact) / exact > 0.03:
                problems.append(f"Monte Carlo t VaR {k}: {got:.5f} vs closed form {exact:.5f}")
        if tl["mc_t_es_99"] < tl["mc_t_var_99"]:
            problems.append("Monte Carlo ES below VaR")
        return problems

    def check_ranges(self, state: State) -> list:
        """Recompute cluster shares of variance with plain numpy and re-derive each status."""
        problems = []
        r = state.returns

        def shares(weights):
            w = np.array([weights[t] for t in r.columns])
            cov = np.cov(r.values.T, ddof=1) * 252
            contrib = w * (cov @ w) / float(w @ cov @ w)
            out = {}
            for t, v in zip(r.columns, contrib):
                c = state.clusters.get(t, "Other")
                out[c] = out.get(c, 0.0) + float(v)
            return out

        def verify(rows, weights, label):
            ref_sh = shares(weights)
            if abs(sum(x["share"] for x in rows) - 1) > 1e-6:
                problems.append(f"{label}: cluster shares do not sum to 1")
            for x in rows:
                if not np.isclose(x["share"], ref_sh[x["cluster"]], atol=1e-8):
                    problems.append(f"{label}: {x['cluster']} share {x['share']:.5f} vs independent {ref_sh[x['cluster']]:.5f}")
                want = "below" if x["share"] < x["low"] else "above" if x["share"] > x["high"] else "within"
                if want != x["status"]:
                    problems.append(f"{label}: {x['cluster']} status inconsistent")

        verify(state.ranges, state.weights, "Current portfolio")
        for sc in state.scenarios:
            verify(sc["ranges"], sc["weights"], f"Scenario '{sc['name']}'")
        return problems

    # 2. report -------------------------------------------------------------
    @staticmethod
    def _tokens(text):
        return set(re.findall(r"\d+(?:\.\d+)?", text))

    def allowed_numbers(self, state: State) -> set:
        allowed = set()
        for v in state.facts.values():
            allowed |= self._tokens(str(v))
        # structural numbers that are not metrics
        allowed |= {"95", "99", "1", "100", "252"}
        return allowed

    def check_report(self, state: State, text: str) -> list:
        problems = []
        allowed = self.allowed_numbers(state)
        # strip the dates, they are covered by the facts
        for tok in sorted(self._tokens(text)):
            if tok.lstrip("0") == "" or tok in allowed:
                continue
            problems.append(f"Number '{tok}' in the narrative is not in the computed results")
        # "sell-off" names a market event (e.g. the COVID-19 sell-off), it is not advice
        low = text.lower().replace("sell-off", "selloff")
        for w in BANNED_WORDS:
            if re.search(rf"\b{re.escape(w)}\b", low):
                problems.append(f"Narrative contains advice-style wording: '{w}'")
        if len(text.split()) < 40:
            problems.append("Narrative is too short to be useful")
        return problems
