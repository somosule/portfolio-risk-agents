"""What-if tool: how much risk does a tilt add, and does it fit a client's risk tolerance?"""
from .. import riskmetrics as rm
from .base import State

# Illustrative annualised volatility limits by client risk profile. Assumptions, not advice.
PROFILE_LIMITS = {"cautious": 0.08, "balanced": 0.12, "growth": 0.16}

DEFAULT_SCENARIOS = [
    {"name": "More equity risk", "changes": {"SPY": 0.10, "AGG": -0.10}},
    {"name": "More diversifiers", "changes": {"GLD": 0.05, "SPY": -0.05}},
]


class ScenarioAgent:
    name = "scenario_agent"

    def run(self, state: State) -> State:
        cfg = state.config
        profile = cfg.get("profile", "balanced")
        limit = PROFILE_LIMITS[profile]
        base_p = rm.portfolio_returns(state.returns, state.weights)
        base_vol = rm.annualised_vol(base_p)
        state.profile = {"name": profile, "vol_limit": limit, "base_vol": base_vol, "base_fits": base_vol <= limit}

        for sc in cfg.get("scenarios") or []:
            new = dict(state.weights)
            missing = [t for t in sc["changes"] if t not in new]
            if missing:
                state.issues.append(f"Scenario '{sc['name']}' skipped: not in portfolio: {', '.join(missing)}")
                continue
            for t, d in sc["changes"].items():
                new[t] += d
            if min(new.values()) < -1e-9:
                state.issues.append(f"Scenario '{sc['name']}' skipped: it would need a negative weight")
                continue
            p = rm.portfolio_returns(state.returns, new)
            rc = rm.risk_contributions(state.returns, new)
            vol = rm.annualised_vol(p)
            state.scenarios.append({
                "name": sc["name"],
                "changes": sc["changes"],
                "weights": new,
                "ann_vol": vol,
                "delta_vol": vol - base_vol,
                "hist_var_99": rm.historical_var(p, 0.99),
                "tracking_error": float((p - base_p).std(ddof=1) * (rm.TRADING_DAYS ** 0.5)),
                "top_risk_asset": rc.idxmax(),
                "top_risk_share": float(rc.max()),
                "fits": vol <= limit,
            })
        state.say(self.name, f"Evaluated {len(state.scenarios)} scenario(s) against the {profile} profile",
                  vol_limit=limit)
        return state
