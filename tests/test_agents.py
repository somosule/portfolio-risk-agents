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
                          {"name": "Too big", "changes": {"CCC": -0.5, "AAA": 0.5}}],
            "events": [{"name": "Synthetic drop", "start": "2021-03-01", "end": "2021-06-30"},
                       {"name": "Before the data", "start": "2008-09-12", "end": "2008-11-20"}],
            "shocks": [{"name": "Shock A", "shocks": {"AAA": -0.2, "BBB": 0.02}},
                       {"name": "Shock none", "shocks": {"ZZZ": -0.2}}],
            "clusters": {"AAA": "Growth", "BBB": "Defensive", "CCC": "Diversifiers"},
            "horizon": 5, "t_df": 5, "n_sims": 200000}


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


def test_stress_and_tail(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    names = [e["name"] for e in state.stress]
    assert names == ["Synthetic drop", "Shock A"]
    assert any("Before the data" in i for i in state.issues) and any("Shock none" in i for i in state.issues)
    shock = state.stress[1]
    assert shock["port_return"] == pytest.approx(0.5 * -0.2 + 0.3 * 0.02)
    t = state.tail
    assert t["mc_t_var_99"] > t["mc_t_var_975"] > 0
    assert t["mc_t_es_99"] > t["mc_t_var_99"]
    report = (tmp_path / "report.md").read_text()
    assert "Stress tests" in report and "Tail risk over 5 days" in report
    assert (tmp_path / "figures" / "stress_tests.png").exists()


def test_checker_catches_tampered_stress_and_tail(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    chk = CheckerAgent()
    assert chk.check_stress(state) == [] and chk.check_tail(state) == []
    state.stress[0]["port_return"] -= 0.05
    assert any("independent" in p for p in chk.check_stress(state))
    state.tail["mc_t_var_99"] *= 1.2
    assert any("closed form" in p for p in chk.check_tail(state))


def test_risk_ranges(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    assert {r["cluster"] for r in state.ranges} == {"Growth", "Defensive", "Diversifiers"}
    assert sum(r["share"] for r in state.ranges) == pytest.approx(1.0)
    assert all("ranges" in sc for sc in state.scenarios)
    assert "## Risk ranges" in (tmp_path / "report.md").read_text()
    chk = CheckerAgent()
    assert chk.check_ranges(state) == []
    state.ranges[0]["status"] = "below" if state.ranges[0]["status"] != "below" else "above"
    assert any("status inconsistent" in p for p in chk.check_ranges(state))
    state.ranges[0]["share"] += 0.05
    assert any("independent" in p for p in chk.check_ranges(state))


def test_event_name_selloff_is_not_advice(csv_path, tmp_path):
    state = run_pipeline(cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))
    chk = CheckerAgent()
    base = state.narrative
    assert not any("advice-style" in p for p in chk.check_report(state, base + " The COVID-19 sell-off was the worst episode."))
    assert any("advice-style" in p for p in chk.check_report(state, base + " You should sell equities."))


# ---------------------------------------------------------------- backtest
from src.agents import backtest_agent as ba  # noqa: E402


def bt_cfg(csv_path):
    c = cfg(csv_path)
    c["backtest"] = {"window": 120, "rebalance_days": 21, "ema_fast": 20, "ema_slow": 60, "n_boot": 200}
    return c


@pytest.fixture
def bt_state(csv_path, tmp_path):
    return run_pipeline(bt_cfg(csv_path), TemplateLLM(), out_dir=str(tmp_path))


def test_backtest_runs_and_report_section(bt_state, tmp_path):
    bt = bt_state.backtest
    assert [m["key"] for m in bt["metrics"]] == list(ba.RULES) + ["benchmark"]
    assert bt["n_days"] > 300
    assert set(bt["bootstrap"]) == set(ba.RULES) - {"equal"} | {"benchmark"}
    text = (tmp_path / "report.md").read_text()
    assert "## Walk-forward backtest" in text and "Sensitivity" in text
    assert (tmp_path / "figures" / "backtest_growth.png").exists()
    assert "walk-forward backtest" in bt_state.narrative


def test_backtest_weights_valid_and_rules_behave(bt_state):
    bt = bt_state.backtest
    n = len(bt["tickers"])
    for key, tg in bt["targets"].items():
        for w in tg.values():
            assert w.min() >= -1e-9 and w.sum() <= 1 + 1e-9
    for k in bt["idx"]:
        assert bt["targets"]["equal"][k] == pytest.approx(np.full(n, 1 / n))
        assert bt["targets"]["minvar"][k].sum() == pytest.approx(1.0)
        assert bt["targets"]["riskparity"][k].sum() == pytest.approx(1.0)
        # vol targeting only scales down, never up
        assert bt["targets"]["voltarget"][k].sum() <= bt["base"].sum() + 1e-9
    # constant-weight rule starts from cash and only trades back to the same weights
    w = bt["targets"]["current"][bt["idx"][0]]
    assert w == pytest.approx(bt["base"])


def test_backtest_checker_passes_on_clean_run(bt_state):
    chk = CheckerAgent()
    assert chk.check_backtest(bt_state) == []
    assert chk.check_backtest_lookahead(bt_state) == []


def test_costs_never_help_and_zero_cost_equals_gross(bt_state):
    bt = bt_state.backtest
    arr = bt["returns"].values
    tg = bt["targets"]["riskparity"]
    g0, n0, _ = ba.account(arr, tg, 1, 0.0)
    g1, n1, _ = ba.account(arr, tg, 1, 25.0)
    assert np.allclose(g0, n0) and np.allclose(g0, g1)
    assert np.all(n1 <= n0 + 1e-15) and n1.sum() < n0.sum()


def test_checker_catches_tampered_backtest(bt_state):
    chk = CheckerAgent()
    bt = bt_state.backtest
    col = list(bt["net"].columns).index("minvar")
    bt["net"].iloc[5, col] += 0.002
    assert any("independent accounting" in p for p in chk.check_backtest(bt_state))
    bt["net"].iloc[5, col] -= 0.002
    k = bt["idx"][3]
    keep = bt["targets"]["riskparity"][k].copy()
    bt["targets"]["riskparity"][k] = np.array([0.7, 0.1, 0.2])
    assert any("riskparity" in p for p in chk.check_backtest(bt_state))
    bt["targets"]["riskparity"][k] = keep
    keep = bt["targets"]["voltarget"][k].copy()
    bt["targets"]["voltarget"][k] = keep * 0.5
    assert any("voltarget" in p for p in chk.check_backtest(bt_state))
    bt["targets"]["voltarget"][k] = keep
    assert chk.check_backtest(bt_state) == []


def test_lookahead_check_catches_a_leaky_engine(bt_state, monkeypatch):
    """A rule that reads the last day's sign is fine, but not if the engine hands it data from 5 days ahead."""
    chk = CheckerAgent()
    bt = bt_state.backtest

    def last_day_sign(hist, c, base):
        return np.where(hist.values[-1] > 0, 1.0, 0.0) / hist.shape[1]

    def leaky_build(rule, returns, base, c, idx=None):
        idx = ba.rebalance_indices(len(returns), c) if idx is None else idx
        return {k: np.asarray(rule(returns.iloc[: k + 6], c, base), float) for k in idx}

    monkeypatch.setitem(ba.RULES, "leaky", ("Leaky", last_day_sign))
    bt["targets"]["leaky"] = ba.build_targets(last_day_sign, bt["returns"], bt["base"], bt["settings"], bt["idx"])
    assert chk.check_backtest_lookahead(bt_state) == []  # honest engine: no leak
    monkeypatch.setattr(ba, "build_targets", leaky_build)
    bt["targets"]["leaky"] = leaky_build(last_day_sign, bt["returns"], bt["base"], bt["settings"], bt["idx"])
    assert any("lookahead" in p for p in chk.check_backtest_lookahead(bt_state))


def test_min_variance_beats_random_and_ewma_matches_loop():
    rng = np.random.default_rng(1)
    r = pd.DataFrame(rng.normal(0, [0.01, 0.02, 0.015, 0.03], (400, 4)), columns=list("ABCD"))
    c = {**ba.DEFAULTS, "window": 200}
    w = ba.w_min_variance(r, c, None)
    cov = ba.shrunk_cov(r, 200, c["shrink"])
    for _ in range(200):
        x = rng.dirichlet(np.ones(4))
        assert w @ cov @ w <= x @ cov @ x + 1e-12
    x = r["B"].values
    assert ba.ewma_variance(x, 0.94) == pytest.approx(CheckerAgent._ref_ewma_var_path(x.tolist(), 0.94)[-1])


def test_backtest_skipped_with_short_history_and_can_be_disabled(csv_path, tmp_path):
    c = bt_cfg(csv_path)
    c["backtest"] = {"window": 700}
    state = run_pipeline(c, TemplateLLM(), out_dir=str(tmp_path / "a"))
    assert state.backtest is None and any("Backtest skipped" in i for i in state.issues)
    c = bt_cfg(csv_path)
    c["disable_backtest"] = True
    state = run_pipeline(c, TemplateLLM(), out_dir=str(tmp_path / "b"))
    assert state.backtest is None
    assert "Walk-forward backtest" not in (tmp_path / "b" / "report.md").read_text()
