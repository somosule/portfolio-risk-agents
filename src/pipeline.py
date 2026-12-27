import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from . import riskmetrics as rm
from .agents.backtest_agent import BacktestAgent
from .agents.base import State
from .agents.checker_agent import CheckerAgent
from .agents.data_agent import DataAgent
from .agents.llm import TemplateLLM
from .agents.report_agent import ReportAgent, build_facts
from .agents.risk_agent import RiskAgent
from .agents.range_agent import RiskRangeAgent
from .agents.scenario_agent import ScenarioAgent
from .agents.stress_agent import StressAgent
from .agents.tail_agent import TailRiskAgent

MAX_REVISIONS = 2


def run_pipeline(config: dict, llm, out_dir: str = "reports") -> State:
    out = Path(out_dir)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    state = State(config=config)
    checker = CheckerAgent()

    state = DataAgent().run(state)
    state = RiskAgent().run(state)
    state = ScenarioAgent().run(state)
    state = RiskRangeAgent().run(state)
    state = StressAgent().run(state)
    state = TailRiskAgent().run(state)
    state = BacktestAgent().run(state)

    data_problems = checker.check_data(state)
    num_problems = checker.check_numbers(state) + checker.check_scenarios(state) + checker.check_ranges(state) + checker.check_stress(state) + checker.check_tail(state) + checker.check_backtest(state) + checker.check_backtest_lookahead(state)
    for p in data_problems:
        state.issues.append(p)
    state.say(checker.name, "Data checks", problems=data_problems)
    state.say(checker.name, "Independent recomputation", problems=num_problems)
    if num_problems:
        raise RuntimeError("Numbers failed independent check: " + "; ".join(num_problems))

    state.facts = build_facts(state)
    writer = ReportAgent(llm)
    feedback, text, used = None, "", llm.name
    for attempt in range(MAX_REVISIONS + 1):
        text = writer.write(state, feedback)
        feedback = checker.check_report(state, text)
        state.say(checker.name, f"Reviewed draft {attempt + 1}", problems=feedback)
        if not feedback:
            break
    else:
        # the writer could not produce a clean draft, fall back to the deterministic writer
        state.say("orchestrator", "LLM draft rejected after revisions, using template writer")
        text = ReportAgent(TemplateLLM()).write(state)
        used = "template (LLM draft rejected by checker)"
        leftover = checker.check_report(state, text)
        assert not leftover, leftover
    state.narrative = text

    checks = {
        "numbers": "passed (volatility, return, drawdown, VaR, scenarios and stress tests recomputed independently; Monte Carlo VaR checked against the closed form; backtest returns, turnover, costs, optimiser results and signals recomputed independently, and a lookahead test run)",
        "narrative": f"passed after {attempt + 1} draft(s)" if used == llm.name else "template fallback used",
        "writer": used,
    }
    _plots(state, out / "figures")
    (out / "report.md").write_text(ReportAgent.render(state, text, checks))
    (out / "run_log.json").write_text(json.dumps(state.log, indent=2, default=str))
    return state


def _plots(state: State, fig_dir: Path):
    p = rm.portfolio_returns(state.returns, state.weights)
    b = state.benchmark.reindex(p.index)
    fig, ax = plt.subplots(figsize=(8, 4))
    ((1 + p).cumprod()).plot(ax=ax, label="Portfolio")
    ((1 + b).cumprod()).plot(ax=ax, label=state.config["benchmark"])
    ax.set_title("Growth of 1")
    ax.legend()
    fig.tight_layout()
    fig.savefig(fig_dir / "cumulative_return.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 3))
    rm.drawdown_series(p).plot(ax=ax, color="firebrick")
    ax.set_title("Portfolio drawdown")
    fig.tight_layout()
    fig.savefig(fig_dir / "drawdown.png", dpi=130)
    plt.close(fig)

    if state.stress:
        ev = sorted(state.stress, key=lambda e: e["port_return"])
        fig, ax = plt.subplots(figsize=(8, 0.5 * len(ev) + 1.5))
        ax.barh([e["name"] for e in ev], [e["port_return"] * 100 for e in ev], color="firebrick")
        ax.set_xlabel("Portfolio return (%)")
        ax.set_title("Stress tests")
        fig.tight_layout()
        fig.savefig(fig_dir / "stress_tests.png", dpi=130)
        plt.close(fig)

    if state.backtest:
        net = state.backtest["net"]
        fig, ax = plt.subplots(figsize=(8, 4.2))
        for c in net.columns:
            lab = state.backtest["metrics"][list(net.columns).index(c)]["name"]
            ((1 + net[c]).cumprod()).plot(ax=ax, label=lab, lw=1.6 if c in ("equal", "current") else 1.0,
                                           ls="--" if c == "benchmark" else "-")
        ax.set_title("Out-of-sample growth of 1, after costs")
        ax.legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(fig_dir / "backtest_growth.png", dpi=130)
        plt.close(fig)

    corr = state.returns.corr()
    fig, ax = plt.subplots(figsize=(5, 4.5))
    im = ax.imshow(corr, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(corr)), corr.columns, rotation=45)
    ax.set_yticks(range(len(corr)), corr.columns)
    fig.colorbar(im)
    ax.set_title("Daily return correlation")
    fig.tight_layout()
    fig.savefig(fig_dir / "correlation.png", dpi=130)
    plt.close(fig)
