import pandas as pd

from .base import State

MAX_MISSING = 0.05
MAX_FILL_DAYS = 3


class DataAgent:
    name = "data_agent"

    def run(self, state: State) -> State:
        cfg = state.config
        if cfg.get("prices_csv"):
            prices = pd.read_csv(cfg["prices_csv"], index_col=0, parse_dates=True).sort_index()
            state.say(self.name, f"Loaded prices from {cfg['prices_csv']}")
        else:
            prices = self._download(cfg)
        wanted = list(dict.fromkeys(list(cfg["weights"]) + [cfg["benchmark"]]))
        missing_cols = [t for t in wanted if t not in prices.columns]
        if missing_cols:
            state.issues.append(f"No price data for: {', '.join(missing_cols)}")
        prices = prices[[t for t in wanted if t in prices.columns]]

        start = cfg.get("start")
        window = prices.loc[start:] if start else prices
        # drop tickers with too many gaps inside the analysis window, then fill short gaps
        share_missing = window.isna().mean()
        dropped = share_missing[share_missing > MAX_MISSING].index.tolist()
        if dropped:
            state.issues.append(f"Dropped for more than {MAX_MISSING:.0%} missing prices: {', '.join(dropped)}")
            prices = prices.drop(columns=dropped)
        prices = prices.ffill(limit=MAX_FILL_DAYS)
        window = (prices.loc[start:] if start else prices).dropna(how="any")

        if cfg["benchmark"] not in prices.columns:
            raise RuntimeError("Benchmark has no usable data, cannot continue")
        weights = {t: w for t, w in cfg["weights"].items() if t in prices.columns}
        if len(weights) < len(cfg["weights"]):
            total = sum(weights.values())
            weights = {t: w / total for t, w in weights.items()}
            state.issues.append("Weights renormalised after dropping tickers")
        state.prices = window
        state.prices_full = prices  # longer history, used only for historic stress events
        state.weights = weights
        state.say(self.name, f"{window.shape[1]} series, {len(window)} rows, "
                             f"{window.index[0].date()} to {window.index[-1].date()}; "
                             f"full history from {prices.index[0].date()}")
        return state

    @staticmethod
    def _download(cfg):
        import yfinance as yf  # needs internet; not used when --prices is given

        tickers = list(dict.fromkeys(list(cfg["weights"]) + [cfg["benchmark"]]))
        starts = [d for d in (cfg.get("start"), cfg.get("stress_start")) if d]
        data = yf.download(tickers, start=min(starts), end=cfg.get("end"), auto_adjust=True, progress=False)
        return data["Close"]
