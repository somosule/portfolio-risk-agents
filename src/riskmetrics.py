"""Plain pandas/numpy risk functions. The agents call these; the LLM never does maths."""
from statistics import NormalDist

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def simple_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change().dropna(how="any")


def portfolio_returns(returns: pd.DataFrame, weights: dict) -> pd.Series:
    """Daily-rebalanced portfolio return."""
    w = pd.Series(weights).reindex(returns.columns)
    if w.isna().any():
        raise ValueError("weights missing for: " + ", ".join(w.index[w.isna()]))
    return (returns * w).sum(axis=1)


def annualised_return(r: pd.Series) -> float:
    return float((1 + r).prod() ** (TRADING_DAYS / len(r)) - 1)


def annualised_vol(r: pd.Series) -> float:
    return float(r.std(ddof=1) * np.sqrt(TRADING_DAYS))


def sharpe(r: pd.Series, rf: float = 0.0) -> float:
    ex = r - rf / TRADING_DAYS
    return float(ex.mean() / ex.std(ddof=1) * np.sqrt(TRADING_DAYS))


def drawdown_series(r: pd.Series) -> pd.Series:
    wealth = (1 + r).cumprod()
    return wealth / wealth.cummax() - 1


def max_drawdown(r: pd.Series) -> float:
    return float(drawdown_series(r).min())


def historical_var(r: pd.Series, level: float = 0.95) -> float:
    """One-day loss not exceeded with probability `level`, as a positive number."""
    return float(-np.quantile(r, 1 - level))


def historical_es(r: pd.Series, level: float = 0.95) -> float:
    q = np.quantile(r, 1 - level)
    return float(-r[r <= q].mean())


def parametric_var(r: pd.Series, level: float = 0.95) -> float:
    z = NormalDist().inv_cdf(level)
    return float(-(r.mean() - z * r.std(ddof=1)))


def beta(r: pd.Series, bench: pd.Series) -> float:
    return float(np.cov(r, bench, ddof=1)[0, 1] / np.var(bench, ddof=1))


def risk_contributions(returns: pd.DataFrame, weights: dict) -> pd.Series:
    """Share of portfolio variance contributed by each asset (sums to 1)."""
    w = pd.Series(weights).reindex(returns.columns).values
    cov = returns.cov().values * TRADING_DAYS
    port_var = w @ cov @ w
    contrib = w * (cov @ w) / port_var
    return pd.Series(contrib, index=returns.columns)


def asset_table(returns: pd.DataFrame, weights: dict) -> pd.DataFrame:
    rc = risk_contributions(returns, weights)
    rows = {}
    for t in returns.columns:
        r = returns[t]
        rows[t] = {
            "weight": weights[t],
            "ann_return": annualised_return(r),
            "ann_vol": annualised_vol(r),
            "max_drawdown": max_drawdown(r),
            "risk_share": float(rc[t]),
        }
    return pd.DataFrame(rows).T


def portfolio_summary(returns: pd.DataFrame, weights: dict, bench: pd.Series, levels=(0.95, 0.99)) -> dict:
    p = portfolio_returns(returns, weights)
    out = {
        "ann_return": annualised_return(p),
        "ann_vol": annualised_vol(p),
        "sharpe": sharpe(p),
        "max_drawdown": max_drawdown(p),
        "beta": beta(p, bench.reindex(p.index)),
    }
    for lv in levels:
        k = int(round(lv * 100))
        out[f"hist_var_{k}"] = historical_var(p, lv)
        out[f"hist_es_{k}"] = historical_es(p, lv)
        out[f"param_var_{k}"] = parametric_var(p, lv)
    return out
