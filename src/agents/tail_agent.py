"""Student-t Monte Carlo VaR beside historical and normal VaR, on a multi-day horizon."""
from statistics import NormalDist

import numpy as np

from .. import riskmetrics as rm
from .base import State

SEED = 42


class TailRiskAgent:
    name = "tail_agent"

    def run(self, state: State) -> State:
        cfg = state.config
        h, df, n = cfg.get("horizon", 5), cfg.get("t_df", 5), cfg.get("n_sims", 200_000)
        r = state.returns
        w = np.array([state.weights[t] for t in r.columns])
        cov = r.cov().values * h
        rng = np.random.default_rng(SEED)
        z = rng.standard_normal((n, len(w))) @ np.linalg.cholesky(cov).T
        chi = rng.chisquare(df, n) / df
        x = z / np.sqrt(chi)[:, None] * np.sqrt((df - 2) / df)  # t shocks scaled to keep the covariance
        sim = x @ w

        p = rm.portfolio_returns(r, state.weights)
        p_h = np.expm1(np.log1p(p).rolling(h).sum()).dropna()
        out = {"horizon": h, "df": df, "n_sims": n}
        for lv in (0.975, 0.99):
            k = f"{lv * 100:g}".replace(".", "")
            out[f"mc_t_var_{k}"] = float(-np.quantile(sim, 1 - lv))
            out[f"hist_var_{k}"] = float(-np.quantile(p_h, 1 - lv))
            out[f"normal_var_{k}"] = float(-(-NormalDist().inv_cdf(lv) * p.std(ddof=1) * np.sqrt(h)))
        q = np.quantile(sim, 0.01)
        out["mc_t_es_99"] = float(-sim[sim <= q].mean())
        out["levels"] = ["975", "99"]
        state.tail = out
        state.say(self.name, f"{n} Student-t simulations, {h}-day horizon, {df} degrees of freedom",
                  mc_t_var_99=round(out["mc_t_var_99"], 4))
        return state
