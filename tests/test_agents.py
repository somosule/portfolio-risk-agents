import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import riskmetrics as rm  # noqa: E402
from src.agents import reference as ref  # noqa: E402
from src.agents.base import State  # noqa: E402
from src.agents.checker_agent import CheckerAgent  # noqa: E402
from src.agents.data_agent import DataAgent  # noqa: E402
from src.agents.llm import TemplateLLM  # noqa: E402
from src.pipeline import run_pipeline  # noqa: E402

WEIGHTS = {"AAA": 0.5, "BBB": 0.3, "CCC": 0.2}


def make_prices(n=800, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    rets = rng.normal([0.0004, 0.0002, 0.0003, 0.0004], [0.012, 0.006, 0.009, 0.012], size=(n, 4))
    return pd.DataFrame(100 * np.cumprod(1 + rets, axis=0), index=idx, columns=["AAA", "BBB", "CCC", "BENCH"])


@pytest.fixture
def csv_path(tmp_path):
    p = tmp_path / "prices.csv"
    make_prices().to_csv(p)
    return str(p)


def cfg(csv_path):
    return {"weights": dict(WEIGHTS), "benchmark": "BENCH", "start": None, "end": None, "prices_csv": csv_path,
            "profile": "balanced",
            "scenarios": [{"name": "More risk", "changes": {"AAA": 0.2, "BBB": -0.2}},
                          {"name": "Less risk", "changes": {"AAA": -0.3, "BBB": 0.3}},
                          {"name": "Unknown asset", "changes": {"ZZZ": 0.1, "AAA": -0.1}},
                          {"name": "Too big", "changes": {"CCC": -0.5, "AAA": 0.5}}]}


def test_known_values():
    r = pd.Series([0.01, -0.02, 0.015, -0.005, 0.0])
    assert rm.max_drawdown(pd.Series([0.1, -0.5, 0.2])) == pytest.approx(-0.5)
    assert rm.historical_var(pd.Series(np.linspace(-0.05, 0.05, 101)), 0.95) == pytest.approx(0.045)
    assert rm.annualised_vol(r) == pytest.approx(ref.ref_ann_vol(r.tolist()))


def test_risk_contributions_sum_to_one():
    r = rm.simple_returns(make_prices())[["AAA", "BBB", "CCC"]]
    assert rm.risk_contributions(r, WEIGHTS).sum() == pytest.approx(1.0)


def test_reference_matches_pipeline():
    r = rm.simple_returns(make_prices())[["AAA", "BBB", "CCC"]]
    p = rm.portfolio_returns(r, WEIGHTS)
    assert rm.historical_var(p, 0.99) == pytest.approx(ref.ref_hist_var(p.tolist(), 0.99))
    assert rm.max_drawdown(p) == pytest.approx(ref.ref_max_drawdown(p.tolist()))
    assert rm.annualised_return(p) == pytest.approx(ref.ref_ann_return(p.tolist()))


def test_data_agent_drops_gappy_ticker_and_renormalises(tmp_path):
    prices = make_prices()
    prices.loc[prices.index[::3], "CCC"] = np.nan
    p = tmp_path / "gappy.csv"
    prices.to_csv(p)
    state = DataAgent().run(State(config=cfg(str(p))))
    assert "CCC" not in state.prices.columns
    assert sum(state.weights.values()) == pytest.approx(1.0)
    assert any("Dropped" in i for i in state.issues)


def test_checker_catches_invented_number_and_advice(csv_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(Path(csv_path).parent / "o"))
    chk = CheckerAgent()
    good = state.narrative
    assert chk.check_report(state, good) == []
    bad = good + " Volatility is expected to reach 31.7% next year, so you should buy more."
    problems = chk.check_report(state, bad)
    assert any("31.7" in p for p in problems)
    assert any("buy" in p for p in problems)


class FlakyLLM:
    """First draft invents a number, second draft is clean. Tests the revision loop."""

    name = "flaky"

    def __init__(self):
        self.calls = 0
        self.inner = TemplateLLM()

    def complete(self, system, user):
        self.calls += 1
        if self.calls == 1:
            return self.inner.complete(system, user) + " Volatility will probably double to 99.9% soon."
        assert "rejected" in user
        return self.inner.complete(system, user)


def test_revision_loop(csv_path, tmp_path):
    llm = FlakyLLM()
    state = run_pipeline(cfg(csv_path), llm, out_dir=str(tmp_path))
    assert llm.calls == 2
    assert "99.9" not in state.narrative


class StubbornLLM:
    name = "stubborn"

    def complete(self, system, user):
        return "Everything is up 77.7 percent, definitely buy " + "word " * 50


def test_fallback_when_llm_keeps_failing(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), StubbornLLM(), out_dir=str(tmp_path))
    assert "77.7" not in state.narrative
    assert "template" in (tmp_path / "report.md").read_text()


def test_end_to_end_outputs(csv_path, tmp_path):
    run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    assert (tmp_path / "report.md").exists()
    assert (tmp_path / "figures" / "correlation.png").exists()
    log = json.loads((tmp_path / "run_log.json").read_text())
    assert {e["agent"] for e in log} >= {"data_agent", "risk_agent", "checker_agent", "report_agent"}


def test_scenarios_weights_vol_and_limits(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    names = [sc["name"] for sc in state.scenarios]
    assert names == ["More risk", "Less risk"]  # the unknown-asset and negative-weight ones are skipped
    assert any("ZZZ" in i for i in state.issues) and any("negative weight" in i for i in state.issues)
    more, less = state.scenarios
    assert more["delta_vol"] > 0 > less["delta_vol"]
    for sc in state.scenarios:
        assert sum(sc["weights"].values()) == pytest.approx(1.0)
        assert sc["fits"] == (sc["ann_vol"] <= state.profile["vol_limit"])
    assert "What-if scenarios" in (tmp_path / "report.md").read_text()


def test_checker_catches_tampered_scenario(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    chk = CheckerAgent()
    assert chk.check_scenarios(state) == []
    state.scenarios[0]["ann_vol"] *= 1.2
    assert any("independent" in p for p in chk.check_scenarios(state))
    state.scenarios[0]["weights"]["AAA"] += 0.1
    assert any("weights sum" in p for p in chk.check_scenarios(state))
