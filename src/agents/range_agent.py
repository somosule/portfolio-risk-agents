"""Risk ranges: is each part of the portfolio over- or under-risked? Shares of variance by cluster vs ranges."""
from .. import riskmetrics as rm
from .base import State

DEFAULT_CLUSTERS = {"SPY": "Growth", "EFA": "Growth", "VNQ": "Growth",
                    "AGG": "Defensive", "TLT": "Defensive", "GLD": "Diversifiers"}

# Illustrative ranges for each cluster's share of total portfolio variance, by client profile.
# Assumptions for demonstration only, not a recommendation. Clusters not listed get (0, 1).
RANGES = {
    "cautious": {"Growth": (0.40, 0.65), "Defensive": (0.25, 0.50), "Diversifiers": (0.00, 0.15)},
    "balanced": {"Growth": (0.55, 0.80), "Defensive": (0.10, 0.35), "Diversifiers": (0.00, 0.15)},
    "growth": {"Growth": (0.70, 0.90), "Defensive": (0.05, 0.25), "Diversifiers": (0.00, 0.15)},
}


def cluster_shares(returns, weights, clusters):
    rc = rm.risk_contributions(returns, weights)
    out = {}
    for t, v in rc.items():
        out[clusters.get(t, "Other")] = out.get(clusters.get(t, "Other"), 0.0) + float(v)
    return out


def classify(shares, ranges):
    rows = []
    for c, sh in shares.items():
        lo, hi = ranges.get(c, (0.0, 1.0))
        status = "below" if sh < lo else "above" if sh > hi else "within"
        rows.append({"cluster": c, "share": sh, "low": lo, "high": hi, "status": status})
    return rows


class RiskRangeAgent:
    name = "range_agent"

    def run(self, state: State) -> State:
        cfg = state.config
        clusters = cfg.get("clusters") or DEFAULT_CLUSTERS
        ranges = RANGES[cfg.get("profile", "balanced")]
        state.clusters = clusters
        state.ranges = classify(cluster_shares(state.returns, state.weights, clusters), ranges)
        for sc in state.scenarios:
            sc["ranges"] = classify(cluster_shares(state.returns, sc["weights"], clusters), ranges)
        out = [r["cluster"] + " " + r["status"] for r in state.ranges if r["status"] != "within"]
        state.say(self.name, f"{len(out)} cluster(s) outside range", outside=out)
        return state
