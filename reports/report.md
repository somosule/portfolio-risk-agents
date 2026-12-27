# Portfolio risk report

Period: 2015-01-05 to 2026-12-24 (3012 daily returns). Benchmark: SPY. Analysis only, not investment advice.

## Summary

Over 3012 trading days from 2015-01-05 to 2026-12-24, the portfolio returned 7.6% a year with 10.6% annualised volatility (Sharpe ratio 0.75).

The worst peak-to-trough fall was -23.2%. Beta to SPY was 0.55.

On a one-day horizon, historical VaR was 0.98% at 95% and 1.74% at 99%; expected shortfall at 99% was 2.75%.

SPY contributed the largest share of portfolio variance (53.9%) against a weight of 35%.

Against an illustrative balanced volatility limit of 12%, the current portfolio is within the limit. In the scenario 'More equity risk', volatility moves to 12.0% (a change of +1.5 percentage points) and is above the limit. In the scenario 'More diversifiers', volatility moves to 10.0% (a change of -0.5 percentage points) and is within the limit.

Against illustrative risk ranges, 2 of 3 clusters are outside their range (Growth above, Defensive below).

Across 5 stress tests, the worst result was a return of -25.9% in 'Global financial crisis'.

Over 5 days, 99% VaR was 3.89% from a Student-t Monte Carlo (5 degrees of freedom), against 3.79% from history and 3.46% under a normal assumption.

A walk-forward backtest from 2008-01-07 to 2026-12-24 tested 6 portfolio rules after a trading cost of 5 basis points, with each rule using only data available at the time. The current mix had a Sharpe ratio of 0.63 against 0.63 for equal weight, and the highest after-cost Sharpe ratio was 0.74 for Risk parity. The 95% interval for the Sharpe difference against equal weight excluded zero in 0 of 5 comparisons. Where the interval includes zero, the difference cannot be separated from chance.

## Portfolio metrics

| Metric | Value |
|---|---|
| Annualised return | 7.6% |
| Annualised volatility | 10.6% |
| Sharpe ratio (rf = 0) | 0.75 |
| Maximum drawdown | -23.2% |
| Beta to SPY | 0.55 |
| 1-day historical VaR 95% | 0.98% |
| 1-day historical VaR 99% | 1.74% |
| 1-day parametric (normal) VaR 99% | 1.52% |
| 1-day expected shortfall 99% | 2.75% |

## Assets

| Asset | Weight | Ann. return | Ann. vol | Max drawdown | Share of portfolio variance |
|---|---|---|---|---|---|
| SPY | 35% | 13.2% | 17.6% | -33.7% | 53.9% |
| EFA | 15% | 7.4% | 17.2% | -34.2% | 21.5% |
| AGG | 25% | 1.6% | 5.2% | -18.4% | 5.1% |
| TLT | 10% | -1.1% | 14.7% | -48.4% | 1.9% |
| GLD | 5% | 9.4% | 16.5% | -34.9% | 2.2% |
| VNQ | 10% | 5.6% | 20.1% | -42.4% | 15.4% |

## What-if scenarios

Client profile: balanced (illustrative annualised volatility limit 12%; an assumption for demonstration, not a recommendation).

| Scenario | Weight changes | Ann. vol | Change (pp) | 1-day VaR 99% | Tracking error | Largest risk share | Vs limit |
|---|---|---|---|---|---|---|---|
| Current portfolio | none | 10.6% | n/a | 1.74% | n/a | SPY (53.9%) | within |
| More equity risk | SPY +10%, AGG -10% | 12.0% | +1.5 | 2.00% | 1.8% | SPY (62.9%) | above |
| More diversifiers | GLD +5%, SPY -5% | 10.0% | -0.5 | 1.63% | 1.2% | SPY (47.0%) | within |

## Risk ranges

Share of total portfolio variance by cluster against illustrative balanced ranges (assumptions for demonstration, not a recommendation). 'Below' means under-risked and 'above' over-risked.

| Cluster | Assets | Share of variance | Range | Status |
|---|---|---|---|---|
| Growth | SPY, EFA, VNQ | 90.8% | 55% to 80% | above |
| Defensive | AGG, TLT | 7.0% | 10% to 35% | below |
| Diversifiers | GLD | 2.2% | 0% to 15% | within |

In the scenario 'More equity risk': Growth above, Defensive below.

In the scenario 'More diversifiers': Growth above, Defensive below.

## Stress tests

Historic episodes apply the actual price moves over each window to today's weights (buy and hold). Hypothetical shocks are illustrative assumptions.

| Test | Type | Window | Portfolio return | Worst asset |
|---|---|---|---|---|
| Global financial crisis | historic | 2008-09-12 to 2008-11-20 | -25.9% | VNQ (-60.7%) |
| 2022 rate shock | historic | 2022-01-03 to 2022-10-14 | -23.2% | VNQ (-32.3%) |
| COVID-19 sell-off | historic | 2020-02-19 to 2020-03-23 | -19.9% | VNQ (-41.5%) |
| Equity sell-off | shock | n/a | -11.3% | VNQ (-25.0%) |
| Rates up 1pp | shock | n/a | -5.8% | TLT (-17.0%) |

![stress](figures/stress_tests.png)

## Tail risk over 5 days

Monte Carlo with 200,000 simulations from a multivariate Student-t distribution (5 degrees of freedom, covariance from the daily returns, zero mean).

| Measure | 97.5% | 99% |
|---|---|---|
| Student-t Monte Carlo VaR | 2.96% | 3.89% |
| Historical VaR (5-day overlapping returns) | 2.82% | 3.79% |
| Normal VaR | 2.91% | 3.46% |
| Student-t Monte Carlo expected shortfall | n/a | 5.13% |

## Walk-forward backtest

Out of sample from 2008-01-07 to 2026-12-24 (4,773 daily returns). Each rule is re-estimated every 21 trading days using only the previous data (covariances use the last 252 days, shrunk 20% towards their diagonal) and trades 1 day after the signal. Trading cost is 5 basis points per unit traded. All settings were fixed before running and are not tuned. Weights are long-only and any part not invested earns zero (cash, rf = 0).

| Rule | Net return | Ann. vol | Sharpe | Max drawdown | 1-day VaR 99% | Turnover per year | Cost drag | Avg largest weight |
|---|---|---|---|---|---|---|---|---|
| Current mix (monthly rebalance) | 7.2% | 12.1% | 0.63 | -36.1% | 2.22% | 0.3x | 0.02% | 35% |
| Equal weight | 6.8% | 11.3% | 0.63 | -31.8% | 2.00% | 0.4x | 0.02% | 17% |
| Minimum variance | 3.3% | 5.4% | 0.64 | -19.8% | 0.91% | 0.5x | 0.02% | 87% |
| Risk parity | 5.4% | 7.5% | 0.74 | -22.1% | 1.30% | 0.5x | 0.03% | 41% |
| Volatility target (EWMA) | 5.3% | 8.0% | 0.69 | -19.2% | 1.46% | 1.1x | 0.06% | 29% |
| EMA trend filter | 4.3% | 7.6% | 0.59 | -19.5% | 1.31% | 1.4x | 0.07% | 16% |
| SPY buy and hold (no costs) | 11.1% | 19.8% | 0.63 | -51.5% | 3.65% | n/a | n/a | n/a |

Turnover is the sum of absolute weight changes, two-sided, per year. Cost drag is gross minus net annual return.

### Is the difference from equal weight real?

Circular block bootstrap (1,000 resamples, blocks of 21 days) of the daily return differences, after costs. If the 95% interval contains zero, the Sharpe difference cannot be told apart from chance.

| Rule | Sharpe difference vs equal weight | 95% interval | Excludes zero? |
|---|---|---|---|
| Current mix (monthly rebalance) | +0.00 | -0.11 to +0.14 | no |
| Minimum variance | +0.00 | -0.30 to +0.30 | no |
| Risk parity | +0.11 | -0.08 to +0.28 | no |
| Volatility target (EWMA) | +0.05 | -0.15 to +0.28 | no |
| EMA trend filter | -0.04 | -0.37 to +0.30 | no |
| SPY buy and hold (no costs) | +0.00 | -0.25 to +0.29 | no |

### Sensitivity (after-cost Sharpe ratio)

Results under other cost levels and execution delays, shown for every rule so the table is not a search for the best case.

| Setting | Current mix (monthly rebalance) | Equal weight | Minimum variance | Risk parity | Volatility target (EWMA) | EMA trend filter |
|---|---|---|---|---|---|---|
| Cost 0 bps | 0.64 | 0.63 | 0.64 | 0.74 | 0.69 | 0.60 |
| Cost 5 bps | 0.63 | 0.63 | 0.64 | 0.74 | 0.69 | 0.59 |
| Cost 10 bps | 0.63 | 0.63 | 0.63 | 0.73 | 0.68 | 0.58 |
| Cost 25 bps | 0.63 | 0.63 | 0.62 | 0.72 | 0.66 | 0.56 |
| Trade delay 0 day(s), cost 5 bps | 0.64 | 0.64 | 0.65 | 0.74 | 0.72 | 0.61 |
| Trade delay 1 day(s), cost 5 bps | 0.63 | 0.63 | 0.64 | 0.74 | 0.69 | 0.59 |
| Trade delay 2 day(s), cost 5 bps | 0.64 | 0.63 | 0.62 | 0.73 | 0.64 | 0.61 |

| Rule | Setting | Sharpe |
|---|---|---|
| Volatility target | target 6% | 0.68 |
| Volatility target | target 8% | 0.69 |
| Volatility target | target 10% | 0.69 |
| Volatility target | lambda 0.90 | 0.69 |
| Volatility target | lambda 0.94 | 0.69 |
| Volatility target | lambda 0.97 | 0.68 |
| EMA trend filter | EMA 20/100 | 0.73 |
| EMA trend filter | EMA 50/200 | 0.59 |
| EMA trend filter | EMA 100/250 | 0.71 |

![backtest](figures/backtest_growth.png)


![cumulative](figures/cumulative_return.png)

![drawdown](figures/drawdown.png)

![correlation](figures/correlation.png)

## Data and review notes

- No data issues found
- Number check (independent recomputation): passed (volatility, return, drawdown, VaR, scenarios and stress tests recomputed independently; Monte Carlo VaR checked against the closed form; backtest returns, turnover, costs, optimiser results and signals recomputed independently, and a lookahead test run)
- Narrative check: passed after 1 draft(s)
- Narrative writer: template
