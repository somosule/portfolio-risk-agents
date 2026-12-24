from .. import riskmetrics as rm
from .base import State


class RiskAgent:
    name = "risk_agent"

    def run(self, state: State) -> State:
        prices = state.prices
        bench_col = state.config["benchmark"]
        returns_all = rm.simple_returns(prices)
        state.benchmark = returns_all[bench_col]
        state.returns = returns_all[list(state.weights)]
        state.assets = rm.asset_table(state.returns, state.weights)
        state.summary = rm.portfolio_summary(state.returns, state.weights, state.benchmark)
        state.say(self.name, "Computed portfolio and asset risk metrics",
                  ann_vol=round(state.summary["ann_vol"], 4), hist_var_95=round(state.summary["hist_var_95"], 4))
        return state
