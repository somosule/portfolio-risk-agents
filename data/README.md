# Data

No data files are stored in this repo. By default the data agent downloads daily adjusted close prices from Yahoo Finance with `yfinance` (free, no account needed, needs internet).

To use your own prices instead, save a CSV with a Date column first and one column per ticker, then run:

```bash
python3 src/run.py --prices data/my_prices.csv --weights AAA=0.5 BBB=0.5 --benchmark AAA
```
