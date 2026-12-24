"""Independent re-implementations used by the checker agent.

Deliberately written differently from riskmetrics.py (loops and sorting instead of
pandas shortcuts) so that a bug in one is unlikely to be repeated in the other.
"""
import math


def ref_ann_vol(values):
    n = len(values)
    mean = sum(values) / n
    var = sum((x - mean) ** 2 for x in values) / (n - 1)
    return math.sqrt(var) * math.sqrt(252)


def ref_ann_return(values):
    growth = 1.0
    for x in values:
        growth *= 1 + x
    return growth ** (252 / len(values)) - 1


def ref_max_drawdown(values):
    wealth, peak, worst = 1.0, 1.0, 0.0
    for x in values:
        wealth *= 1 + x
        peak = max(peak, wealth)
        worst = min(worst, wealth / peak - 1)
    return worst


def ref_hist_var(values, level):
    """Linear-interpolated empirical quantile, computed by hand."""
    xs = sorted(values)
    pos = (1 - level) * (len(xs) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(xs) - 1)
    q = xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)
    return -q
