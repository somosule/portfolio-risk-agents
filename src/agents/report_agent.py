import json

from .. import riskmetrics as rm
from .base import State

SYSTEM = (
    "You are a risk analyst writing the summary section of a portfolio risk report. "
    "Use ONLY the numbers given in FACTS_JSON, copied exactly as written. Do not calculate, round, "
    "estimate or add any other number. Do not give investment advice or predictions. "
    "Write 3 or 4 short paragraphs in plain English."
)


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def pp(x):
    return f"{x * 100:+.1f}"


def build_facts(state: State) -> dict:
    s, a, cfg = state.summary, state.assets, state.config
    top = a["risk_share"].idxmax()
    facts = {
        "n_days": str(len(state.returns)),
        "start": str(state.returns.index[0].date()),
        "end": str(state.returns.index[-1].date()),
        "benchmark": cfg["benchmark"],
        "ann_return": pct(s["ann_return"]),
        "ann_vol": pct(s["ann_vol"]),
        "sharpe": f"{s['sharpe']:.2f}",
        "max_drawdown": pct(s["max_drawdown"]),
        "beta": f"{s['beta']:.2f}",
        "hist_var_95": pct(s["hist_var_95"], 2),
        "hist_var_99": pct(s["hist_var_99"], 2),
        "hist_es_99": pct(s["hist_es_99"], 2),
        "top_risk_asset": top,
        "top_risk_share": pct(a.loc[top, "risk_share"]),
        "top_risk_weight": pct(a.loc[top, "weight"], 0),
    }
    if state.profile:
        facts["profile"] = state.profile["name"]
        facts["vol_limit"] = pct(state.profile["vol_limit"], 0)
        facts["base_fit"] = "within" if state.profile["base_fits"] else "above"
        facts["n_scenarios"] = str(len(state.scenarios))
        for i, sc in enumerate(state.scenarios, 1):
            facts[f"sc{i}_name"] = sc["name"]
            facts[f"sc{i}_vol"] = pct(sc["ann_vol"])
            facts[f"sc{i}_dvol"] = pp(sc["delta_vol"])
            facts[f"sc{i}_fit"] = "within" if sc["fits"] else "above"
    return facts


class ReportAgent:
    name = "report_agent"

    def __init__(self, llm):
        self.llm = llm

    def write(self, state: State, feedback: list | None = None) -> str:
        if state.facts is None:
            state.facts = build_facts(state)
        user = "FACTS_JSON:\n" + json.dumps({"facts": state.facts}, indent=2) + "\nEND_FACTS\n"
        if feedback:
            user += "\nA reviewer rejected your previous draft for these reasons. Fix them:\n- " + "\n- ".join(feedback)
        text = self.llm.complete(SYSTEM, user).strip()
        state.say(self.name, "Drafted narrative", llm=self.llm.name, revision=bool(feedback))
        return text

    @staticmethod
    def render(state: State, narrative: str, checks: dict) -> str:
        s, a, f = state.summary, state.assets, state.facts
        w = a.copy()
        lines = [
            f"# Portfolio risk report",
            "",
            f"Period: {f['start']} to {f['end']} ({f['n_days']} daily returns). Benchmark: {f['benchmark']}. "
            "Analysis only, not investment advice.",
            "",
            "## Summary",
            "",
            narrative,
            "",
            "## Portfolio metrics",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Annualised return | {pct(s['ann_return'])} |",
            f"| Annualised volatility | {pct(s['ann_vol'])} |",
            f"| Sharpe ratio (rf = 0) | {s['sharpe']:.2f} |",
            f"| Maximum drawdown | {pct(s['max_drawdown'])} |",
            f"| Beta to {f['benchmark']} | {s['beta']:.2f} |",
            f"| 1-day historical VaR 95% | {pct(s['hist_var_95'], 2)} |",
            f"| 1-day historical VaR 99% | {pct(s['hist_var_99'], 2)} |",
            f"| 1-day parametric (normal) VaR 99% | {pct(s['param_var_99'], 2)} |",
            f"| 1-day expected shortfall 99% | {pct(s['hist_es_99'], 2)} |",
            "",
            "## Assets",
            "",
            "| Asset | Weight | Ann. return | Ann. vol | Max drawdown | Share of portfolio variance |",
            "|---|---|---|---|---|---|",
        ]
        for t, r in w.iterrows():
            lines.append(f"| {t} | {pct(r['weight'], 0)} | {pct(r['ann_return'])} | {pct(r['ann_vol'])} | "
                         f"{pct(r['max_drawdown'])} | {pct(r['risk_share'])} |")
        if state.scenarios:
            pr = state.profile
            lines += ["", "## What-if scenarios", "",
                      f"Client profile: {pr['name']} (illustrative annualised volatility limit {pct(pr['vol_limit'], 0)}; "
                      "an assumption for demonstration, not a recommendation).", "",
                      "| Scenario | Weight changes | Ann. vol | Change (pp) | 1-day VaR 99% | Tracking error | Largest risk share | Vs limit |",
                      "|---|---|---|---|---|---|---|---|",
                      f"| Current portfolio | none | {pct(pr['base_vol'])} | n/a | {pct(s['hist_var_99'], 2)} | n/a | "
                      f"{f['top_risk_asset']} ({f['top_risk_share']}) | {'within' if pr['base_fits'] else 'above'} |"]
            for sc in state.scenarios:
                ch = ", ".join(f"{t} {d * 100:+.0f}%" for t, d in sc["changes"].items())
                lines.append(f"| {sc['name']} | {ch} | {pct(sc['ann_vol'])} | {sc['delta_vol'] * 100:+.1f} | "
                             f"{pct(sc['hist_var_99'], 2)} | {pct(sc['tracking_error'])} | "
                             f"{sc['top_risk_asset']} ({pct(sc['top_risk_share'])}) | {'within' if sc['fits'] else 'above'} |")
        lines += ["", "![cumulative](figures/cumulative_return.png)", "",
                  "![drawdown](figures/drawdown.png)", "", "![correlation](figures/correlation.png)", "",
                  "## Data and review notes", ""]
        lines += [f"- Data issue: {i}" for i in state.issues] or ["- No data issues found"]
        lines += [f"- Number check (independent recomputation): {checks['numbers']}",
                  f"- Narrative check: {checks['narrative']}",
                  f"- Narrative writer: {checks['writer']}", ""]
        return "\n".join(lines)
