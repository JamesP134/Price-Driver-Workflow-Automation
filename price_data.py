import sys
import numpy as np
import yfinance as yf


def get_significant_moves(ticker: str) -> list[dict]:
    """
    Pull 3 years of daily prices for `ticker` and return the top 15
    statistically significant single-day moves, ranked by absolute magnitude.

    A move is significant if |log_return| > 2 × trailing 60-day rolling stdev.

    Returns a list of dicts: {date, return_pct, direction}
    """
    df = yf.download(ticker, period="3y", auto_adjust=True, progress=False)

    if df.empty:
        raise ValueError(f"No price data returned for ticker '{ticker}'. Check that it is valid.")

    close = df["Close"].squeeze()

    if len(close) < 61:
        raise ValueError(
            f"Only {len(close)} trading days of data for '{ticker}'; need at least 61 to compute rolling stdev."
        )

    log_returns = np.log(close / close.shift(1)).dropna()
    simple_returns = (close / close.shift(1) - 1).dropna()

    rolling_stdev = log_returns.rolling(window=60).std()

    valid = rolling_stdev.dropna().index
    log_returns = log_returns.loc[valid]
    rolling_stdev = rolling_stdev.loc[valid]

    threshold = 2 * rolling_stdev
    significant = log_returns[log_returns.abs() > threshold].copy()

    top15 = significant.abs().nlargest(15).index
    significant = significant.loc[top15].sort_index()

    moves = []
    for date, ret in significant.items():
        moves.append({
            "date": date.strftime("%Y-%m-%d"),
            "return_pct": round(float(simple_returns.loc[date]) * 100, 2),
            "direction": "up" if ret > 0 else "down",
        })

    moves.sort(key=lambda m: abs(m["return_pct"]), reverse=True)
    return moves


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    print(f"\nFetching significant price moves for {ticker}...\n")

    moves = get_significant_moves(ticker)

    print(f"{'#':<4} {'Date':<12} {'Return %':>10}  {'Direction'}")
    print("-" * 36)
    for i, m in enumerate(moves, 1):
        arrow = "▲" if m["direction"] == "up" else "▼"
        print(f"{i:<4} {m['date']:<12} {m['return_pct']:>+9.2f}%  {arrow} {m['direction']}")

    print(f"\n{len(moves)} significant moves found.")
