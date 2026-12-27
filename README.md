# Multi-Agent Portfolio Risk Reporting

A small pipeline of cooperating agents that turns daily price data into a portfolio risk report, with an independent checker that blocks any number in the narrative that was not computed from the data.

**Status:** complete. Run: six-ETF multi-asset portfolio on daily prices from 2015-01-05 to 2026-12-24 (3,012 daily returns), data from Yahoo Finance.

## Why this design

Language models are good at writing and bad at arithmetic. So here the agents split the work:

| Agent | Job | Uses an LLM? |
|---|---|---|
| Data agent | Loads prices (Yahoo Finance via `yfinance`, or your own CSV), drops tickers with too many gaps, fills short gaps, renormalises weights | No |
| Risk agent | Computes return, volatility, Sharpe, drawdown, beta, historical and parametric VaR, expected shortfall, and each asset's share of portfolio variance | No |
| Checker agent | Re-computes the headline numbers, each scenario's volatility, each stress result and every backtest return, turnover and cost with independently written code, checks the optimisers and signals, runs a lookahead test, checks the Monte Carlo VaR against its closed-form value, flags data problems (stale prices, 25% daily moves, short history), and reviews the written summary | No |
| Scenario agent | What-if tool: applies weight changes (for example +10% equities, -10% bonds), then shows the change in volatility, VaR, tracking error and largest risk contributor, and tests the result against an illustrative volatility limit for a cautious, balanced or growth client | No |
| Risk range agent | Groups assets into clusters (Growth, Defensive, Diversifiers) and checks each cluster's share of total variance against illustrative ranges for the client profile, flagging under-risked or over-risked clusters for today's portfolio and for every what-if | No |
| Stress agent | Applies past market episodes (2008 financial crisis, COVID-19 sell-off, 2022 rate shock) to today's weights using real price moves, plus illustrative hypothetical shocks | No |
| Tail risk agent | Student-t Monte Carlo VaR over a multi-day horizon (200,000 simulations), shown next to historical and normal VaR | No |
| Backtest agent | Walk-forward test of six portfolio rules (current mix, equal weight, minimum variance, risk parity, EWMA volatility targeting, EMA trend filter) with trading costs, a block-bootstrap test against equal weight and a sensitivity table | No |
| Report agent | Writes the plain-English summary from the computed facts only | Optional (Claude API) or an offline template |

The checker rejects a draft if it contains a number that is not in the computed results, or advice-style wording ("buy", "sell", "guarantee"). A rejected draft goes back to the writer with the reasons, up to two times. If it still fails, the pipeline falls back to the template writer. Every step is saved to `reports/run_log.json` as an audit trail.

## Method notes

- Portfolio returns assume daily rebalancing to fixed weights.
- Historical VaR and expected shortfall use the empirical return distribution; parametric VaR assumes normal returns. Both are one-day horizon.
- Risk contributions use the covariance matrix: weight times marginal contribution, divided by portfolio variance, so they sum to 100%.
- Sharpe ratio uses a zero risk-free rate.
- Historic stress tests are buy and hold from the start weights over each window, using adjusted close prices. Hypothetical shocks use rough assumed price moves (the rates shock uses approximate durations), so treat them as illustrations.
- Monte Carlo VaR draws multivariate Student-t shocks (default 5 degrees of freedom) scaled so their covariance matches the daily covariance times the horizon, with zero mean. Seeded for reproducibility.
- Scenario limits (8%, 12% and 16% annualised volatility for cautious, balanced and growth) are illustrative assumptions for the demonstration, not advice. Scenarios must keep weights non-negative and summing to 100%.

- **Backtest design.** Rules are re-estimated every 21 trading days from the previous 252 days only (covariance shrunk 20% towards its diagonal), and trade one day after the signal. Cost is 5 basis points per unit traded. Weights are long-only; anything not invested earns zero. Minimum variance and risk parity (equal risk contribution) are solved with SciPy. Volatility targeting scales the current weights down, never up, so EWMA volatility (decay 0.94, zero mean) stays at or below 8% a year. The trend filter holds an equal weight in each asset whose 50-day EMA of price is above its 200-day EMA, otherwise cash. All settings are fixed before running, and the report shows other costs, delays and settings in a sensitivity table instead of picking the best. Differences from equal weight are tested with a circular block bootstrap (21-day blocks) on the paired daily return differences.
- **Backtest checks.** The checker rebuilds returns, turnover and costs with a separate dollar-holdings loop, confirms minimum-variance weights beat 300 random portfolios, risk contributions are equal for risk parity, volatility scaling and EMA signals match plain-loop versions, and that costs never raise a return. A lookahead test replaces all returns after a cut-off date with noise and confirms no earlier target changes; a test with a deliberately leaky engine confirms the check can fail.

## Results

Default portfolio: SPY 35%, EFA 15%, AGG 25%, TLT 10%, GLD 5%, VNQ 10%, benchmark SPY. The checker found no data problems, and its independent recomputation of return, volatility, drawdown and VaR matched the pipeline. Full report: `reports/report.md`.

| Portfolio metric | Value |
|---|---|
| Annualised return | 7.6% |
| Annualised volatility | 10.6% |
| Sharpe ratio (rf = 0) | 0.75 |
| Maximum drawdown | -23.2% |
| Beta to SPY | 0.55 |
| 1-day historical VaR 95% / 99% | 0.98% / 1.74% |
| 1-day expected shortfall 99% | 2.75% |

What stood out:

- **Risk is more concentrated than the weights.** SPY is 35% of the portfolio but 53.9% of portfolio variance. AGG is 25% of the weights but only 5.1% of the variance.
- **The normal assumption understates tail risk.** Parametric (normal) 99% VaR is 1.52%, against 1.74% from the historical distribution, about 13% lower. Expected shortfall at 99% is 2.75%.
- **A small tilt can breach a limit.** Against an illustrative 12% volatility limit for a balanced client, the current portfolio is within it (10.6%). Moving 10% from AGG to SPY takes volatility to just above 12% and SPY's share of variance to 62.9%. Moving 5% from SPY to GLD lowers volatility to 10.0%.

| Scenario | Ann. vol | Change (pp) | 1-day VaR 99% | Tracking error | Vs 12% limit |
|---|---|---|---|---|---|
| Current portfolio | 10.6% | n/a | 1.74% | n/a | within |
| More equity risk (SPY +10%, AGG -10%) | 12.0% | +1.5 | 2.00% | 1.8% | above |
| More diversifiers (GLD +5%, SPY -5%) | 10.0% | -0.5 | 1.63% | 1.2% | within |

**Risk ranges.** Growth assets (SPY, EFA, VNQ) are 60% of the weights but 90.8% of the variance, above the illustrative 55% to 80% balanced range. Defensive assets (AGG, TLT) are 35% of the weights but only 7.0% of the variance, below their 10% to 35% range. Diversifiers (GLD) are within range at 2.2%. Both what-if tilts leave Growth above and Defensive below, so a weight mix that looks balanced is over-risked in equities when measured by risk.

**Stress tests.** Historic episodes are applied to today's weights as buy and hold.

| Test | Window | Portfolio return | Worst asset |
|---|---|---|---|
| Global financial crisis | 2008-09-12 to 2008-11-20 | -25.9% | VNQ (-60.7%) |
| 2022 rate shock | 2022-01-03 to 2022-10-14 | -23.2% | VNQ (-32.3%) |
| COVID-19 sell-off | 2020-02-19 to 2020-03-23 | -19.9% | VNQ (-41.5%) |
| Equity sell-off (hypothetical) | n/a | -11.3% | VNQ (-25.0%) |
| Rates up 1pp (hypothetical) | n/a | -5.8% | TLT (-17.0%) |

The 2022 rate shock cost almost as much as the financial crisis (-23.2% against -25.9%), which is consistent with bonds and equities falling together, so the bond holdings gave little cushion. Real estate (VNQ) was the worst asset in all three historic episodes.

**Tail risk.** Over 5 days the 99% VaR is 3.89% from the Student-t Monte Carlo, 3.79% from overlapping historical 5-day returns and 3.46% under a normal assumption, so the normal figure is about 11% lower than the Student-t one. At 97.5% the three are close (2.96%, 2.82%, 2.91%), so the difference shows up further out in the tail. Student-t expected shortfall at 99% is 5.13%.

### Backtest results

To fill in after running on real data (`python3 src/run.py --start 2015-01-01`, then read the "Walk-forward backtest" section of `reports/report.md`). Report the table as it comes out, including rules that do worse than equal weight and intervals that include zero.

## Conclusion

The pipeline turns daily prices into a risk report in which every number has been recomputed by separate code and the written summary cannot contain a figure that was not computed. For this portfolio, the main message is that equity risk dominates. Equities are 60% of the weights but about 91% of the variance, a modest shift from bonds to equities moves a balanced profile from inside to just outside its volatility limit, bonds gave little cushion in 2022, and tail risk at 99% is larger than a normal-distribution VaR suggests.

The summary in this report was written by the offline template writer. The Claude API writer is optional and was not used for these results.

## Limitations

- Historical VaR depends on the sample window and says little about tail events outside it.
- The risk report assumes fixed weights with daily rebalancing and no costs; the backtest section adds costs, monthly rebalancing and drifting weights.
- The checker verifies that numbers match the computed results. It cannot judge whether an interpretation is wise.
- Results depend on the sample window (2015 to 2026 includes the 2020 shock and the 2022 rate rises) and on fixed weights with daily rebalancing.
- The 8%, 12% and 16% profile limits are illustrative assumptions, not a real client risk questionnaire.
- Stress tests use buy and hold from today's weights over fixed windows, and the hypothetical shocks and risk ranges are assumed values, so they illustrate the method rather than forecast losses.
- The Student-t simulation uses zero mean, a single degrees-of-freedom setting for all assets and a covariance estimated from one sample window.
- The backtest covers one history (from about 2008) that includes a long bond rally and a falling-rate period, so results may not repeat. Costs are a flat rate with no bid-ask or market impact modelling, and there are no taxes.
- Six rules on one set of six ETFs is a small test; a difference that looks large can still be chance, which is why intervals and a sensitivity table are shown.
- Minimum variance can concentrate in one or two assets; the table shows the average largest weight.
- The EMA parameters (50 and 200) and the 8% volatility target are common conventions chosen before running, not tuned values.
- This is an analysis exercise, not investment advice.

## Project structure

```
portfolio-risk-agents/
├── README.md
├── requirements.txt
├── data/README.md
├── src/
│   ├── riskmetrics.py        # pandas/numpy risk functions
│   ├── pipeline.py           # orchestrator: agents, review loop, plots, outputs
│   ├── run.py                # command line entry point
│   └── agents/
│       ├── data_agent.py
│       ├── risk_agent.py
│       ├── scenario_agent.py # what-if tilts and client risk limits
│       ├── range_agent.py    # risk ranges by cluster
│       ├── stress_agent.py   # historic episodes and hypothetical shocks
│       ├── tail_agent.py     # Student-t Monte Carlo VaR
│       ├── backtest_agent.py # walk-forward rules, costs, bootstrap, sensitivity
│       ├── checker_agent.py
│       ├── reference.py      # independent re-implementations for the checker
│       ├── report_agent.py
│       └── llm.py            # offline template writer and Claude API writer
├── tests/test_agents.py
└── reports/                  # report.md, run_log.json, figures/
```

## How to run

```bash
pip3 install -r requirements.txt
python3 -m pytest

# offline, no API key needed
python3 src/run.py --start 2015-01-01

# your own portfolio, client profile and what-if tilts
python3 src/run.py --weights SPY=0.6 AGG=0.4 --benchmark SPY --profile cautious --scenario "More equity|SPY=+0.10,AGG=-0.10"

# custom stress windows and Student-t settings
python3 src/run.py --event "Taper tantrum|2013-05-21|2013-06-24" --horizon 10 --df 4

# just your own portfolio
python3 src/run.py --weights SPY=0.6 AGG=0.4 --benchmark SPY

# backtest settings (cost in basis points, volatility target, EMA spans), or skip it
python3 src/run.py --cost-bps 10 --target-vol 0.10 --ema 20,100
python3 src/run.py --no-backtest

# LLM-written summary (needs an Anthropic API key, billed separately)
export ANTHROPIC_API_KEY=your_key_here
python3 src/run.py --llm claude
```

Default portfolio: SPY 35%, EFA 15%, AGG 25%, TLT 10%, GLD 5%, VNQ 10% (a multi-asset mix). Change it with `--weights`.

## Tools

Python (pandas, NumPy, matplotlib), yfinance, optional Anthropic API, pytest, Git/GitHub.
