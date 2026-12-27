"""LLM back ends. The pipeline runs without any API key using TemplateLLM."""
import json
import os
import re


class TemplateLLM:
    """Offline writer. Builds the narrative straight from the facts, no API call."""

    name = "template"

    def complete(self, system: str, user: str) -> str:
        facts = json.loads(re.search(r"FACTS_JSON:\n(.*?)\nEND_FACTS", user, re.S).group(1))
        f = facts["facts"]
        lines = [
            f"Over {f['n_days']} trading days from {f['start']} to {f['end']}, the portfolio returned "
            f"{f['ann_return']} a year with {f['ann_vol']} annualised volatility (Sharpe ratio {f['sharpe']}).",
            f"The worst peak-to-trough fall was {f['max_drawdown']}. Beta to {f['benchmark']} was {f['beta']}.",
            f"On a one-day horizon, historical VaR was {f['hist_var_95']} at 95% and {f['hist_var_99']} at 99%; "
            f"expected shortfall at 99% was {f['hist_es_99']}.",
            f"{f['top_risk_asset']} contributed the largest share of portfolio variance ({f['top_risk_share']}) "
            f"against a weight of {f['top_risk_weight']}.",
        ]
        if "profile" in f:
            sent = [f"Against an illustrative {f['profile']} volatility limit of {f['vol_limit']}, "
                    f"the current portfolio is {f['base_fit']} the limit."]
            for i in range(1, int(f["n_scenarios"]) + 1):
                sent.append(f"In the scenario '{f[f'sc{i}_name']}', volatility moves to {f[f'sc{i}_vol']} "
                            f"(a change of {f[f'sc{i}_dvol']} percentage points) and is {f[f'sc{i}_fit']} the limit.")
            lines.append(" ".join(sent))
        if "range_n" in f:
            lines.append(f"Against illustrative risk ranges, {f['range_n_out']} of {f['range_n']} clusters are outside "
                         f"their range ({f['range_out']}).")
        if "stress_worst_name" in f:
            lines.append(f"Across {f['n_stress']} stress tests, the worst result was a return of {f['stress_worst_ret']} in "
                         f"'{f['stress_worst_name']}'.")
        if "tail_t_var_99" in f:
            lines.append(f"Over {f['tail_h']} days, 99% VaR was {f['tail_t_var_99']} from a Student-t Monte Carlo "
                         f"({f['tail_df']} degrees of freedom), against {f['tail_hist_var_99']} from history and "
                         f"{f['tail_normal_var_99']} under a normal assumption.")
        if "bt_start" in f:
            lines.append(f"A walk-forward backtest from {f['bt_start']} to {f['bt_end']} tested {f['bt_n_rules']} portfolio rules after "
                         f"a trading cost of {f['bt_cost']} basis points, with each rule using only data available at the time. "
                         f"The current mix had a Sharpe ratio of {f['bt_cur_sharpe']} against {f['bt_eq_sharpe']} for equal weight, "
                         f"and the highest after-cost Sharpe ratio was {f['bt_best_sharpe']} for {f['bt_best_name']}. "
                         f"The 95% interval for the Sharpe difference against equal weight excluded zero in {f['bt_sig_n']} of "
                         f"{f['bt_cmp_n']} comparisons. Where the interval includes zero, the difference cannot be separated from chance.")
        return "\n\n".join(lines)


class ClaudeLLM:
    """Calls the Anthropic API. Needs `pip install anthropic` and ANTHROPIC_API_KEY."""

    name = "claude"

    def __init__(self, model: str | None = None):
        import anthropic  # imported lazily so the offline mode needs no extra package

        self.client = anthropic.Anthropic()
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    def complete(self, system: str, user: str) -> str:
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=1200,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in msg.content if b.type == "text")


def get_llm(kind: str):
    if kind == "template":
        return TemplateLLM()
    if kind == "claude":
        return ClaudeLLM()
    raise ValueError(f"unknown llm: {kind}")
