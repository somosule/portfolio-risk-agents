import json

from .. import riskmetrics as rm
from .backtest_agent import RULES
from .base import State

RULE_KEYS = list(RULES)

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
    if state.ranges:
        out = [f"{r['cluster']} {r['status']}" for r in state.ranges if r["status"] != "within"]
        facts["range_n"] = str(len(state.ranges))
        facts["range_n_out"] = str(len(out))
        facts["range_out"] = ", ".join(out) if out else "none"
    if state.stress:
        worst = min(state.stress, key=lambda e: e["port_return"])
        facts["stress_worst_name"] = worst["name"]
        facts["stress_worst_ret"] = pct(worst["port_return"])
        facts["n_stress"] = str(len(state.stress))
    if state.tail:
        t = state.tail
        facts["tail_h"] = str(t["horizon"])
        facts["tail_df"] = str(t["df"])
        facts["tail_t_var_99"] = pct(t["mc_t_var_99"], 2)
        facts["tail_normal_var_99"] = pct(t["normal_var_99"], 2)
        facts["tail_hist_var_99"] = pct(t["hist_var_99"], 2)
    if state.backtest:
        bt = state.backtest
        rules = [m for m in bt["metrics"] if m["key"] != "benchmark"]
        by = {m["key"]: m for m in rules}
        best = max(rules, key=lambda m: m["sharpe"])
        facts["bt_start"], facts["bt_end"] = bt["start"], bt["end"]
        facts["bt_n_rules"] = str(len(rules))
        facts["bt_cost"] = f"{bt['settings']['cost_bps']:g}"
        facts["bt_cur_sharpe"] = f"{by['current']['sharpe']:.2f}"
        facts["bt_eq_sharpe"] = f"{by['equal']['sharpe']:.2f}"
        facts["bt_best_name"] = best["name"]
        facts["bt_best_sharpe"] = f"{best['sharpe']:.2f}"
        comp = {k: v for k, v in bt["bootstrap"].items() if k != "benchmark"}
        facts["bt_cmp_n"] = str(len(comp))
        facts["bt_sig_n"] = str(sum(v["excludes_zero"] for v in comp.values()))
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
    def _backtest_section(state: State) -> list:
        bt = state.backtest
        c = bt["settings"]
        out = ["", "## Walk-forward backtest", "",
               f"Out of sample from {bt['start']} to {bt['end']} ({bt['n_days']:,} daily returns). Each rule is re-estimated every "
               f"{c['rebalance_days']} trading days using only the previous data (covariances use the last {c['window']} days, "
               f"shrunk {c['shrink']:.0%} towards their diagonal) and trades {c['delay']} day after the signal. "
               f"Trading cost is {c['cost_bps']:g} basis points per unit traded. All settings were fixed before running and are not tuned. "
               "Weights are long-only and any part not invested earns zero (cash, rf = 0).", "",
               "| Rule | Net return | Ann. vol | Sharpe | Max drawdown | 1-day VaR 99% | Turnover per year | Cost drag | Avg largest weight |",
               "|---|---|---|---|---|---|---|---|---|"]
        for m in bt["metrics"]:
            bench = m["key"] == "benchmark"
            out.append(f"| {m['name']} | {pct(m['ann_return'])} | {pct(m['ann_vol'])} | {m['sharpe']:.2f} | {pct(m['max_drawdown'])} | "
                       f"{pct(m['hist_var_99'], 2)} | {'n/a' if bench else f'{m['turnover']:.1f}x'} | "
                       f"{'n/a' if bench else pct(m['cost_drag'], 2)} | {'n/a' if bench else pct(m['max_weight'], 0)} |")
        out += ["", "Turnover is the sum of absolute weight changes, two-sided, per year. Cost drag is gross minus net annual return.",
                "", "### Is the difference from equal weight real?", "",
                f"Circular block bootstrap ({c['n_boot']:,} resamples, blocks of {c['block']} days) of the daily return differences, "
                "after costs. If the 95% interval contains zero, the Sharpe difference cannot be told apart from chance.", "",
                "| Rule | Sharpe difference vs equal weight | 95% interval | Excludes zero? |", "|---|---|---|---|"]
        names = {m["key"]: m["name"] for m in bt["metrics"]}
        for k, b in bt["bootstrap"].items():
            out.append(f"| {names[k]} | {b['diff']:+.2f} | {b['low']:+.2f} to {b['high']:+.2f} | {'yes' if b['excludes_zero'] else 'no'} |")
        keys = list(RULE_KEYS)
        out += ["", "### Sensitivity (after-cost Sharpe ratio)", "",
                "Results under other cost levels and execution delays, shown for every rule so the table is not a search for the best case.", "",
                "| Setting | " + " | ".join(names[k] for k in keys) + " |", "|---|" + "---|" * len(keys)]
        for bps, row in bt["sens_cost"].items():
            out.append(f"| Cost {bps:g} bps | " + " | ".join(f"{row[k]:.2f}" for k in keys) + " |")
        for d, row in bt["sens_delay"].items():
            out.append(f"| Trade delay {d} day(s), cost {c['cost_bps']:g} bps | " + " | ".join(f"{row[k]:.2f}" for k in keys) + " |")
        out += ["", "| Rule | Setting | Sharpe |", "|---|---|---|"]
        for r in bt["sens_params"]:
            out.append(f"| {r['rule']} | {r['setting']} | {r['sharpe']:.2f} |")
        out += ["", "![backtest](figures/backtest_growth.png)", ""]
        return out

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
        if state.ranges:
            lines += ["", "## Risk ranges", "",
                      f"Share of total portfolio variance by cluster against illustrative {state.profile['name']} ranges "
                      "(assumptions for demonstration, not a recommendation). 'Below' means under-risked and 'above' over-risked.", "",
                      "| Cluster | Assets | Share of variance | Range | Status |", "|---|---|---|---|---|"]
            for r in state.ranges:
                members = ", ".join(t for t in state.weights if state.clusters.get(t, "Other") == r["cluster"])
                lines.append(f"| {r['cluster']} | {members} | {pct(r['share'])} | {pct(r['low'], 0)} to {pct(r['high'], 0)} | {r['status']} |")
            for sc in state.scenarios:
                out = [f"{r['cluster']} {r['status']}" for r in sc["ranges"] if r["status"] != "within"]
                lines.append(f"\nIn the scenario '{sc['name']}': " + (", ".join(out) if out else "all clusters within range") + ".")
        if state.stress:
            lines += ["", "## Stress tests", "",
                      "Historic episodes apply the actual price moves over each window to today's weights (buy and hold). "
                      "Hypothetical shocks are illustrative assumptions.", "",
                      "| Test | Type | Window | Portfolio return | Worst asset |", "|---|---|---|---|---|"]
            for e in sorted(state.stress, key=lambda x: x["port_return"]):
                win = f"{e['start']} to {e['end']}" if e["kind"] == "historic" else "n/a"
                lines.append(f"| {e['name']} | {e['kind']} | {win} | {pct(e['port_return'])} | "
                             f"{e['worst_asset']} ({pct(e['worst_asset_return'])}) |")
            lines += ["", "![stress](figures/stress_tests.png)"]
        if state.tail:
            t = state.tail
            lines += ["", f"## Tail risk over {t['horizon']} days", "",
                      f"Monte Carlo with {t['n_sims']:,} simulations from a multivariate Student-t distribution "
                      f"({t['df']} degrees of freedom, covariance from the daily returns, zero mean).", "",
                      "| Measure | 97.5% | 99% |", "|---|---|---|",
                      f"| Student-t Monte Carlo VaR | {pct(t['mc_t_var_975'], 2)} | {pct(t['mc_t_var_99'], 2)} |",
                      f"| Historical VaR ({t['horizon']}-day overlapping returns) | {pct(t['hist_var_975'], 2)} | {pct(t['hist_var_99'], 2)} |",
                      f"| Normal VaR | {pct(t['normal_var_975'], 2)} | {pct(t['normal_var_99'], 2)} |",
                      f"| Student-t Monte Carlo expected shortfall | n/a | {pct(t['mc_t_es_99'], 2)} |"]
        if state.backtest:
            lines += ReportAgent._backtest_section(state)
        lines += ["", "![cumulative](figures/cumulative_return.png)", "",
                  "![drawdown](figures/drawdown.png)", "", "![correlation](figures/correlation.png)", "",
                  "## Data and review notes", ""]
        lines += [f"- Data issue: {i}" for i in state.issues] or ["- No data issues found"]
        lines += [f"- Number check (independent recomputation): {checks['numbers']}",
                  f"- Narrative check: {checks['narrative']}",
                  f"- Narrative writer: {checks['writer']}", ""]
        return "\n".join(lines)
