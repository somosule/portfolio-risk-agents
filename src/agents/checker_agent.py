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
        low = text.lower()
        for w in BANNED_WORDS:
            if re.search(rf"\b{re.escape(w)}\b", low):
                problems.append(f"Narrative contains advice-style wording: '{w}'")
        if len(text.split()) < 40:
            problems.append("Narrative is too short to be useful")
        return problems
