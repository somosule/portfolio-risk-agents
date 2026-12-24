# Multi-Agent Portfolio Risk Reporting

A small pipeline of cooperating agents that turns daily price data into a portfolio risk report, with an independent checker that blocks any number in the narrative that was not computed from the data.

**Status:** in progress. Results are added below once the pipeline has been run on real market data.

## Why this design

Language models are good at writing and bad at arithmetic. So here the agents split the work:

| Agent | Job | Uses an LLM? |
|---|---|---|
| Data agent | Loads prices (Yahoo Finance via `yfinance`, or your own CSV), drops tickers with too many gaps, fills short gaps, renormalises weights | No |
| Risk agent | Computes return, volatility, Sharpe, drawdown, beta, historical and parametric VaR, expected shortfall, and each asset's share of portfolio variance | No |
| Checker agent | Re-computes the headline numbers and each scenario's volatility with independently written code, flags data problems (stale prices, 25% daily moves, short history), and reviews the written summary | No |
| Scenario agent | What-if tool: applies weight changes (for example +10% equities, -10% bonds), then shows the change in volatility, VaR, tracking error and largest risk contributor, and tests the result against an illustrative volatility limit for a cautious, balanced or growth client | No |
| Report agent | Writes the plain-English summary from the computed facts only | Optional (Claude API) or an offline template |

The checker rejects a draft if it contains a number that is not in the computed results, or advice-style wording ("buy", "sell", "guarantee"). A rejected draft goes back to the writer with the reasons, up to two times. If it still fails, the pipeline falls back to the template writer. Every step is saved to `reports/run_log.json` as an audit trail.

## Method notes

- Portfolio returns assume daily rebalancing to fixed weights.
- Historical VaR and expected shortfall use the empirical return distribution; parametric VaR assumes normal returns. Both are one-day horizon.
- Risk contributions use the covariance matrix: weight times marginal contribution, divided by portfolio variance, so they sum to 100%.
- Sharpe ratio uses a zero risk-free rate.
- Scenario limits (8%, 12% and 16% annualised volatility for cautious, balanced and growth) are illustrative assumptions for the demonstration, not advice. Scenarios must keep weights non-negative and summing to 100%.

## Results

_To be completed after running on real data. Fill in from `reports/report.md`._

## Limitations

- Historical VaR depends on the sample window and says little about tail events outside it.
- Fixed weights with daily rebalancing ignore trading costs.
- The checker verifies that numbers match the computed results. It cannot judge whether an interpretation is wise.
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

# just your own portfolio
python3 src/run.py --weights SPY=0.6 AGG=0.4 --benchmark SPY

# LLM-written summary (needs an Anthropic API key, billed separately)
export ANTHROPIC_API_KEY=your_key_here
python3 src/run.py --llm claude
```

Default portfolio: SPY 35%, EFA 15%, AGG 25%, TLT 10%, GLD 5%, VNQ 10% (a multi-asset mix). Change it with `--weights`.

## Tools

Python (pandas, NumPy, matplotlib), yfinance, optional Anthropic API, pytest, Git/GitHub.
