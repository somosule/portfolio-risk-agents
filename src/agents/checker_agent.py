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

    # 1b. backtest ----------------------------------------------------------
    @staticmethod
    def _ref_account(returns, targets, delay, cost_bps):
        """Independent accounting with dollar holdings instead of drifting weights. Returns (gross, net, turnover) lists."""
        T, N = len(returns), len(returns[0])
        arrive = {k + 1 + delay: w for k, w in targets.items() if k + 1 + delay < T}
        value = [0.0] * N
        cash = 1.0
        gross, net, turn = [], [], []
        for t in range(T):
            total = sum(value) + cash
            cost = 0.0
            tu = 0.0
            if t in arrive:
                tgt = arrive[t]
                new_val = [float(tgt[i]) * total for i in range(N)]
                tu = sum(abs(new_val[i] - value[i]) for i in range(N)) / total
                cost = tu * cost_bps / 1e4
                value, cash = new_val, total - sum(new_val)
            grown = [value[i] * (1 + returns[t][i]) for i in range(N)]
            new_total = sum(grown) + cash
            g = new_total / total - 1
            gross.append(g)
            net.append(g - cost)
            turn.append(tu)
            value = grown
        return gross, net, turn

    @staticmethod
    def _ref_ewma_var_path(x, lam):
        """EWMA variance after each day, as a plain loop (value at k uses data up to and including k)."""
        var = sum(v * v for v in x[:20]) / min(20, len(x))
        out = []
        for v in x:
            var = lam * var + (1 - lam) * v * v
            out.append(var)
        return out

    @staticmethod
    def _ref_ema_path(series, span):
        a = 2.0 / (span + 1)
        ema = series[0]
        out = [ema]
        for v in series[1:]:
            ema = a * v + (1 - a) * ema
            out.append(ema)
        return out

    def check_backtest(self, state: State) -> list:
        from .backtest_agent import RULES, sharpe_np  # local import avoids a cycle at module load

        bt = state.backtest
        if not bt:
            return []
        problems = []
        cfg, idx, start = bt["settings"], bt["idx"], bt["start_pos"]
        returns = bt["returns"]
        arr = returns.values
        rl = arr.tolist()
        N = arr.shape[1]
        eps = 1e-9

        # a. weight constraints
        for key, tg in bt["targets"].items():
            for k, w in tg.items():
                if w.min() < -eps or w.sum() > 1 + eps:
                    problems.append(f"{key}: invalid weights at index {k} (min {w.min():.4f}, sum {w.sum():.4f})")
                    break
            if key in ("equal", "minvar", "riskparity", "current"):
                for k, w in tg.items():
                    if abs(w.sum() - 1) > 1e-6:
                        problems.append(f"{key}: weights sum to {w.sum():.6f} at index {k}")
                        break

        # b. independent accounting of returns, turnover and costs
        for key in RULES:
            g, n, tu = self._ref_account(rl, bt["targets"][key], cfg["delay"], cfg["cost_bps"])
            got = bt["net"][key].values
            if not np.allclose(got, n[start:], atol=1e-10):
                problems.append(f"{key}: net returns differ from independent accounting (max gap {np.max(np.abs(got - np.array(n[start:]))):.2e})")
            if not np.allclose(bt["turnover"][key], tu[start:], atol=1e-10):
                problems.append(f"{key}: turnover differs from independent accounting")
            if np.any(np.array(n) > np.array(g) + 1e-15):
                problems.append(f"{key}: costs increased a return")
            if not np.allclose(bt["gross"][key].values, g[start:], atol=1e-10):
                problems.append(f"{key}: gross returns differ from independent accounting")

        # c. costs only ever hurt
        for key in RULES:
            tot = {b: sum(np.log1p(self._ref_account(rl, bt["targets"][key], cfg["delay"], b)[1])) for b in (0.0, cfg["cost_bps"], 25.0)}
            if not (tot[0.0] >= tot[cfg["cost_bps"]] >= tot[25.0]):
                problems.append(f"{key}: total return is not decreasing in cost")

        # d. reported metrics recomputed from the net return series
        for row in bt["metrics"]:
            x = bt["net"][row["key"]].values.tolist()
            ref_vals = {"ann_return": ref.ref_ann_return(x), "ann_vol": ref.ref_ann_vol(x),
                        "max_drawdown": ref.ref_max_drawdown(x), "hist_var_99": ref.ref_hist_var(x, 0.99)}
            for k, v in ref_vals.items():
                if not np.isclose(row[k], v, atol=1e-8, rtol=1e-6):
                    problems.append(f"{row['key']}: {k} {row[k]:.6f} vs independent {v:.6f}")
            m = sum(x) / len(x)
            sd = ref.ref_ann_vol(x) / np.sqrt(252)
            if not np.isclose(row["sharpe"], m / sd * np.sqrt(252), atol=1e-8):
                problems.append(f"{row['key']}: Sharpe differs from independent value")

        # e. rule-specific independent checks at every rebalance date
        rng = np.random.default_rng(0)
        rand = np.vstack([np.eye(N), rng.dirichlet(np.ones(N), 300)])

        def cov_at(k):
            s = np.cov(arr[k + 1 - cfg["window"]: k + 1].T, ddof=1) * 252
            return (1 - cfg["shrink"]) * s + cfg["shrink"] * np.diag(np.diag(s))

        for k in idx:
            c = cov_at(k)
            w = bt["targets"]["minvar"][k]
            if w @ c @ w > min(float(np.einsum("ij,jk,ik->i", rand, c, rand).min()), 1.0) + 1e-9:
                problems.append(f"minvar: not minimal at index {k}")
                break
        for k in idx:
            c = cov_at(k)
            w = bt["targets"]["riskparity"][k]
            rc = w * (c @ w) / (w @ c @ w)
            if np.max(np.abs(rc - 1.0 / N)) > 2e-3:
                problems.append(f"riskparity: risk contributions not equal at index {k} (max gap {np.max(np.abs(rc - 1.0 / N)):.4f})")
                break

        base = bt["base"]
        port = (arr @ base).tolist()
        path = self._ref_ewma_var_path(port, cfg["ewma_lambda"])
        for k in idx:
            vol = (path[k] * 252) ** 0.5
            want = base * min(1.0, cfg["target_vol"] / vol)
            if not np.allclose(bt["targets"]["voltarget"][k], want, atol=1e-9):
                problems.append(f"voltarget: weights differ from independent EWMA scaling at index {k}")
                break

        wealth = np.cumprod(1 + arr, axis=0)
        fast = [self._ref_ema_path(wealth[:, i].tolist(), cfg["ema_fast"]) for i in range(N)]
        slow = [self._ref_ema_path(wealth[:, i].tolist(), cfg["ema_slow"]) for i in range(N)]
        for k in idx:
            want = np.array([1.0 / N if fast[i][k] > slow[i][k] else 0.0 for i in range(N)])
            if not np.allclose(bt["targets"]["ema"][k], want):
                problems.append(f"ema: signal differs from independent EMA at index {k}")
                break

        # f. bootstrap point estimates
        for key, b in bt["bootstrap"].items():
            d = sharpe_np(bt["net"][key].values) - sharpe_np(bt["net"]["equal"].values)
            if not np.isclose(b["diff"], d, atol=1e-10):
                problems.append(f"{key}: Sharpe difference vs equal weight differs from independent value")
            if not (b["low"] <= b["high"]):
                problems.append(f"{key}: bootstrap interval reversed")
        return problems

    def check_backtest_lookahead(self, state: State) -> list:
        """Replace every return after a cut-off date with noise and rebuild the targets.
        Targets decided on or before the cut-off must not change, or the rules are peeking at the future.
        The cut-offs sit exactly on rebalance dates, so even a leak of a few days is caught."""
        from .backtest_agent import RULES, build_targets

        bt = state.backtest
        if not bt:
            return []
        returns, cfg, base, idx_all = bt["returns"], bt["settings"], bt["base"], bt["idx"]
        problems = []
        for frac in (1 / 3, 2 / 3):
            cut = idx_all[int(len(idx_all) * frac)]
            rng = np.random.default_rng(123)
            fake = returns.copy()
            fake.iloc[cut + 1:] = rng.normal(0.0, 0.03, size=fake.iloc[cut + 1:].shape)
            idx = [k for k in idx_all if k <= cut]
            for key, (_, rule) in RULES.items():
                alt = build_targets(rule, fake, base, cfg, idx)
                for k in idx:
                    if not np.allclose(alt[k], bt["targets"][key][k], atol=1e-12):
                        problems.append(f"{key}: target at index {k} changed when future returns changed (lookahead)")
                        break
        return list(dict.fromkeys(problems))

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
