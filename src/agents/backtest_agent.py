"""Walk-forward backtest of portfolio construction rules.

Every rule only sees returns up to its decision date. Targets are computed once per rebalance
date, then a separate accounting step turns them into daily returns, turnover and costs, so the
checker can recompute the accounting and test for lookahead independently.

All settings are fixed in advance (see DEFAULTS). Nothing is tuned on the results.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .. import riskmetrics as rm
from .base import State

DEFAULTS = {
    "window": 252,          # trailing days used for covariance estimates
    "rebalance_days": 21,   # roughly monthly
    "delay": 1,             # trade one day after the signal date
    "cost_bps": 5.0,        # cost per unit of traded notional, in basis points
    "ewma_lambda": 0.94,    # RiskMetrics decay for daily data
    "target_vol": 0.08,     # annualised volatility target for the volatility-targeting rule
    "ema_fast": 50,
    "ema_slow": 200,
    "shrink": 0.2,          # covariance shrinkage towards its diagonal
    "n_boot": 1000,
    "block": 21,
    "seed": 7,
}

COST_GRID = (0.0, 5.0, 10.0, 25.0)
VOL_TARGET_GRID = (0.06, 0.08, 0.10)
EMA_GRID = ((20, 100), (50, 200), (100, 250))
LAMBDA_GRID = (0.90, 0.94, 0.97)


# ---------------------------------------------------------------- estimators
def shrunk_cov(hist: pd.DataFrame, window: int, shrink: float) -> np.ndarray:
    """Annualised sample covariance of the last `window` days, shrunk towards its diagonal."""
    s = np.cov(hist.values[-window:].T, ddof=1) * rm.TRADING_DAYS
    return (1 - shrink) * s + shrink * np.diag(np.diag(s))


def ewma_variance(x: np.ndarray, lam: float) -> float:
    """RiskMetrics EWMA variance of a daily series (zero mean), value for the day after the last point."""
    var = float(np.mean(x[:20] ** 2)) if len(x) >= 20 else float(np.mean(x ** 2))
    for v in x:
        var = lam * var + (1 - lam) * v * v
    return var


# ---------------------------------------------------------------- rules
def w_equal(hist, cfg, base):
    n = hist.shape[1]
    return np.full(n, 1.0 / n)


def w_current(hist, cfg, base):
    return base.copy()


def w_min_variance(hist, cfg, base):
    cov = shrunk_cov(hist, cfg["window"], cfg["shrink"])
    n = len(cov)
    res = minimize(lambda w: w @ cov @ w, np.full(n, 1.0 / n), jac=lambda w: 2 * cov @ w,
                   bounds=[(0, 1)] * n, constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
                   method="SLSQP", options={"ftol": 1e-12, "maxiter": 500})
    w = np.clip(res.x, 0, None)
    return w / w.sum()


def w_risk_parity(hist, cfg, base):
    """Equal risk contribution: minimise 0.5 w'Sw - (1/N) sum(log w), then rescale to sum to one."""
    cov = shrunk_cov(hist, cfg["window"], cfg["shrink"])
    n = len(cov)
    vol = np.sqrt(np.diag(cov))
    x0 = (1.0 / vol) / (1.0 / vol).sum()
    res = minimize(lambda w: 0.5 * w @ cov @ w - np.log(w).sum() / n, x0,
                   jac=lambda w: cov @ w - 1.0 / (n * w), bounds=[(1e-10, None)] * n,
                   method="L-BFGS-B", options={"ftol": 1e-15, "gtol": 1e-12, "maxiter": 1000})
    w = res.x
    return w / w.sum()


def w_vol_target(hist, cfg, base):
    """Current weights, scaled down (never up) so EWMA volatility stays at or below the target. Rest is cash."""
    p = hist.values @ base
    vol = np.sqrt(ewma_variance(p, cfg["ewma_lambda"]) * rm.TRADING_DAYS)
    scale = min(1.0, cfg["target_vol"] / vol) if vol > 0 else 1.0
    return base * scale


def w_ema_trend(hist, cfg, base):
    """Equal weight in each asset whose fast EMA of price is above its slow EMA, otherwise cash."""
    n = hist.shape[1]
    wealth = (1 + hist).cumprod()
    fast = wealth.ewm(span=cfg["ema_fast"], adjust=False).mean().iloc[-1]
    slow = wealth.ewm(span=cfg["ema_slow"], adjust=False).mean().iloc[-1]
    return np.where(fast.values > slow.values, 1.0 / n, 0.0)


RULES = {
    "current": ("Current mix (monthly rebalance)", w_current),
    "equal": ("Equal weight", w_equal),
    "minvar": ("Minimum variance", w_min_variance),
    "riskparity": ("Risk parity", w_risk_parity),
    "voltarget": ("Volatility target (EWMA)", w_vol_target),
    "ema": ("EMA trend filter", w_ema_trend),
}


# ---------------------------------------------------------------- engine
def rebalance_indices(n_rows: int, cfg: dict) -> list:
    first = cfg["window"] - 1
    return list(range(first, n_rows - 1, cfg["rebalance_days"]))


def build_targets(rule, returns: pd.DataFrame, base: np.ndarray, cfg: dict, idx=None) -> dict:
    """Target weights decided at each rebalance index using returns up to and including that day only."""
    idx = rebalance_indices(len(returns), cfg) if idx is None else idx
    return {k: np.asarray(rule(returns.iloc[: k + 1], cfg, base), dtype=float) for k in idx}


def account(returns: np.ndarray, targets: dict, delay: int, cost_bps: float):
    """Daily gross return, net return and turnover. Weights drift between rebalances; remainder is cash."""
    T, N = returns.shape
    arrive = {k + 1 + delay: w for k, w in targets.items() if k + 1 + delay < T}
    w = np.zeros(N)
    gross, net, turn = np.zeros(T), np.zeros(T), np.zeros(T)
    for t in range(T):
        cost = 0.0
        if t in arrive:
            tgt = arrive[t]
            turn[t] = np.abs(tgt - w).sum()
            cost = turn[t] * cost_bps / 1e4
            w = tgt.copy()
        g = float(w @ returns[t])
        gross[t], net[t] = g, g - cost
        w = w * (1 + returns[t]) / (1 + g)
    return gross, net, turn


def sharpe_np(x: np.ndarray) -> float:
    s = x.std(ddof=1)
    return float(x.mean() / s * np.sqrt(rm.TRADING_DAYS)) if s > 0 else float("nan")


def block_bootstrap_sharpe_diff(a: np.ndarray, b: np.ndarray, block: int, n_boot: int, seed: int):
    """Circular block bootstrap of the paired daily returns. Returns (observed, low, high) for Sharpe(a) - Sharpe(b)."""
    n = len(a)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(n_boot, n_blocks))
    idx = ((starts[:, :, None] + np.arange(block)[None, None, :]) % n).reshape(n_boot, -1)[:, :n]
    A, B = a[idx], b[idx]
    sa = A.mean(1) / A.std(1, ddof=1)
    sb = B.mean(1) / B.std(1, ddof=1)
    d = (sa - sb) * np.sqrt(rm.TRADING_DAYS)
    return sharpe_np(a) - sharpe_np(b), float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))


def metrics(net: pd.Series, gross: pd.Series, turn: np.ndarray, targets_arr: np.ndarray | None) -> dict:
    years = len(net) / rm.TRADING_DAYS
    out = {
        "ann_return": rm.annualised_return(net),
        "ann_vol": rm.annualised_vol(net),
        "sharpe": rm.sharpe(net),
        "max_drawdown": rm.max_drawdown(net),
        "gross_return": rm.annualised_return(gross),
        "hist_var_99": rm.historical_var(net, 0.99),
        "turnover": float(turn.sum() / years) if turn is not None else 0.0,
    }
    out["cost_drag"] = out["gross_return"] - out["ann_return"]
    out["max_weight"] = float(targets_arr.max(axis=1).mean()) if targets_arr is not None else float("nan")
    return out


class BacktestAgent:
    name = "backtest_agent"

    def run(self, state: State) -> State:
        if state.config.get("disable_backtest"):
            state.say(self.name, "Backtest disabled")
            return state
        cfg = {**DEFAULTS, **(state.config.get("backtest") or {})}
        tickers = list(state.weights)
        px = state.prices_full[tickers].dropna(how="any")
        returns = px.pct_change().dropna()
        base = np.array([state.weights[t] for t in tickers])
        need = cfg["window"] + cfg["rebalance_days"] * 12
        if len(returns) < need:
            state.issues.append(f"Backtest skipped: {len(returns)} daily returns, need at least {need}")
            state.say(self.name, "Skipped, not enough history")
            return state

        idx = rebalance_indices(len(returns), cfg)
        start = idx[0] + 1 + cfg["delay"]  # first day every rule is invested, common for all rules
        arr = returns.values
        dates = returns.index[start:]

        targets, net, gross, turn = {}, {}, {}, {}
        for key, (_, rule) in RULES.items():
            targets[key] = build_targets(rule, returns, base, cfg, idx)
            g, n, tu = account(arr, targets[key], cfg["delay"], cfg["cost_bps"])
            gross[key], net[key], turn[key] = g[start:], n[start:], tu[start:]

        bench_name = state.config["benchmark"]
        bench = state.prices_full[bench_name].pct_change().reindex(returns.index).fillna(0.0).values[start:]
        net_df = pd.DataFrame({k: v for k, v in net.items()}, index=dates)
        net_df["benchmark"] = bench
        gross_df = pd.DataFrame({k: v for k, v in gross.items()}, index=dates)
        gross_df["benchmark"] = bench

        rows = []
        for key in net_df.columns:
            name = RULES[key][0] if key in RULES else f"{bench_name} buy and hold (no costs)"
            tgt_arr = np.array([targets[key][k] for k in idx]) if key in RULES else None
            m = metrics(net_df[key], gross_df[key], turn.get(key), tgt_arr)
            m.update(key=key, name=name)
            rows.append(m)

        boot = {}
        for key in net_df.columns:
            if key == "equal":
                continue
            d, lo, hi = block_bootstrap_sharpe_diff(net_df[key].values, net_df["equal"].values,
                                                    cfg["block"], cfg["n_boot"], cfg["seed"])
            boot[key] = {"diff": d, "low": lo, "high": hi, "excludes_zero": bool(lo > 0 or hi < 0)}

        # sensitivity: costs and execution delay (targets do not change, only the accounting)
        sens_cost = {}
        for bps in COST_GRID:
            sens_cost[bps] = {k: sharpe_np(account(arr, targets[k], cfg["delay"], bps)[1][start:]) for k in RULES}
        sens_delay = {d: {k: sharpe_np(account(arr, targets[k], d, cfg["cost_bps"])[1][start:]) for k in RULES}
                      for d in (0, 1, 2)}

        # sensitivity: the settings of the three rules that have parameters
        sens_params = []
        for tv in VOL_TARGET_GRID:
            c = {**cfg, "target_vol": tv}
            n_ = account(arr, build_targets(w_vol_target, returns, base, c, idx), cfg["delay"], cfg["cost_bps"])[1][start:]
            sens_params.append({"rule": "Volatility target", "setting": f"target {tv:.0%}", "sharpe": sharpe_np(n_)})
        for lam in LAMBDA_GRID:
            c = {**cfg, "ewma_lambda": lam}
            n_ = account(arr, build_targets(w_vol_target, returns, base, c, idx), cfg["delay"], cfg["cost_bps"])[1][start:]
            sens_params.append({"rule": "Volatility target", "setting": f"lambda {lam:.2f}", "sharpe": sharpe_np(n_)})
        for f, s in EMA_GRID:
            c = {**cfg, "ema_fast": f, "ema_slow": s}
            n_ = account(arr, build_targets(w_ema_trend, returns, base, c, idx), cfg["delay"], cfg["cost_bps"])[1][start:]
            sens_params.append({"rule": "EMA trend filter", "setting": f"EMA {f}/{s}", "sharpe": sharpe_np(n_)})

        state.backtest = {
            "settings": cfg, "returns": returns, "base": base, "tickers": tickers, "idx": idx, "start_pos": start,
            "start": str(dates[0].date()), "end": str(dates[-1].date()), "n_days": len(dates),
            "targets": targets, "net": net_df, "gross": gross_df, "turnover": turn,
            "metrics": rows, "bootstrap": boot, "sens_cost": sens_cost, "sens_delay": sens_delay,
            "sens_params": sens_params,
        }
        state.say(self.name, f"Walk-forward backtest of {len(RULES)} rules, {len(dates)} out-of-sample days, "
                             f"{cfg['cost_bps']:g} bps cost, {len(idx)} rebalances",
                  start=state.backtest["start"], end=state.backtest["end"])
        return state
