# Multi-Agent Portfolio Risk Reporting

A small pipeline of cooperating agents that turns daily price data into a portfolio risk report, with an independent checker that blocks any number in the narrative that was not computed from the data.

**Status:** complete. First run: six-ETF multi-asset portfolio on daily prices from 2015-01-05 to 2026-12-24 (3,012 daily returns), data from Yahoo Finance.

## Why this design

Language models are good at writing and bad at arithmetic. So here the agents split the work:

| Agent | Job | Uses an LLM? |
|---|---|---|
| Data agent | Loads prices (Yahoo Finance via `yfinance`, or your own CSV), drops tickers with too many gaps, fills short gaps, renormalises weights | No |
| Risk agent | Computes return, volatility, Sharpe, drawdown, beta, historical and parametric VaR, expected shortfall, and each asset's share of portfolio variance | No |
| Checker agent | Re-computes the headline numbers each scenario's volatility, each stress result, and checks the Monte Carlo VaR against its closed-form value with independently written code, flags data problems (stale prices, 25% daily moves, short history), and reviews the written summary | No |
| Scenario agent | What-if tool: applies weight changes (for example +10% equities, -10% bonds), then shows the change in volatility, VaR, tracking error and largest risk contributor, and tests the result against an illustrative volatility limit for a cautious, balanced or growth client | No |
| Risk range agent | Groups assets into clusters (Growth, Defensive, Diversifiers) and checks each cluster's share of total variance against illustrative ranges for the client profile, flagging under-risked or over-risked clusters for today's portfolio and for every what-if | No |
| Stress agent | Applies past market episodes (2008 financial crisis, COVID-19 sell-off, 2022 rate shock) to today's weights using real price moves, plus illustrative hypothetical shocks | No |
| Tail risk agent | Student-t Monte Carlo VaR over a multi-day horizon (200,000 simulations), shown next to historical and normal VaR | No |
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

## Results

Default portfolio: SPY 35%, EFA 15%, AGG 25%, TLT 10%, GLD 5%, VNQ 10%, benchmark SPY. The checker found no data problems, and its independent recomputation of return, volatility, drawdown and VaR matched the pipeline. Full report: `reports/report.md`. The stress-test and tail-risk sections were added after this first run; see the report for their results.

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

## Conclusion

The pipeline turns daily prices into a risk report in which every number has been recomputed by separate code and the written summary cannot contain a figure that was not computed. For this portfolio, the main message is that equity risk dominates: a modest shift from bonds to equities moves a balanced profile from inside to just outside its volatility limit, and tail risk is larger than a normal-distribution VaR suggests.

The summary in this report was written by the offline template writer. The Claude API writer is optional and was not used for these results.

## Limitations

- Historical VaR depends on the sample window and says little about tail events outside it.
- Fixed weights with daily rebalancing ignore trading costs.
- The checker verifies that numbers match the computed results. It cannot judge whether an interpretation is wise.
- Results depend on the sample window (2015 to 2026 includes the 2020 shock and the 2022 rate rises) and on fixed weights with daily rebalancing.
- The 8%, 12% and 16% profile limits are illustrative assumptions, not a real client risk questionnaire.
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

# LLM-written summary (needs an Anthropic API key, billed separately)
export ANTHROPIC_API_KEY=your_key_here
python3 src/run.py --llm claude
```

Default portfolio: SPY 35%, EFA 15%, AGG 25%, TLT 10%, GLD 5%, VNQ 10% (a multi-asset mix). Change it with `--weights`.

## Tools

Python (pandas, NumPy, matplotlib), yfinance, optional Anthropic API, pytest, Git/GitHub.
