# Portfolio risk report

Period: 2015-01-05 to 2026-12-24 (3012 daily returns). Benchmark: SPY. Analysis only, not investment advice.

## Summary

Over 3012 trading days from 2015-01-05 to 2026-12-24, the portfolio returned 7.6% a year with 10.6% annualised volatility (Sharpe ratio 0.75).

The worst peak-to-trough fall was -23.2%. Beta to SPY was 0.55.

On a one-day horizon, historical VaR was 0.98% at 95% and 1.74% at 99%; expected shortfall at 99% was 2.75%.

SPY contributed the largest share of portfolio variance (53.9%) against a weight of 35%.

Against an illustrative balanced volatility limit of 12%, the current portfolio is within the limit. In the scenario 'More equity risk', volatility moves to 12.0% (a change of +1.5 percentage points) and is above the limit. In the scenario 'More diversifiers', volatility moves to 10.0% (a change of -0.5 percentage points) and is within the limit.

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

![cumulative](figures/cumulative_return.png)

![drawdown](figures/drawdown.png)

![correlation](figures/correlation.png)

## Data and review notes

- No data issues found
- Number check (independent recomputation): passed (volatility, return, drawdown, VaR recomputed independently)
- Narrative check: passed after 1 draft(s)
- Narrative writer: template
