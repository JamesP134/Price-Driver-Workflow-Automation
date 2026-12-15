import asyncio
import json
import sys
from pathlib import Path

import yfinance as yf

from price_data import get_significant_moves
from research import research_moves
from synthesis import synthesize
from report import generate_report


def main(ticker: str) -> None:
    ticker = ticker.upper()

    # Step 1: price data
    print(f"\n[1/4] Fetching price data for {ticker}...")
    moves = get_significant_moves(ticker)
    print(f"      {len(moves)} significant moves identified.")

    # Company name and date range — used by synthesis
    info = yf.Ticker(ticker).info
    company_name = info.get("longName", ticker)
    dates = [m["date"] for m in moves]
    start_date = min(dates)
    end_date = max(dates)

    # Step 2: research (parallel)
    print(f"\n[2/4] Researching significant moves in parallel...")
    research_results = asyncio.run(research_moves(ticker, moves))

    # Step 3: synthesis
    print(f"\n[3/4] Synthesizing findings...")
    try:
        synthesis_data = synthesize(ticker, company_name, research_results, start_date, end_date)
    except ValueError as exc:
        fallback_path = Path("output") / f"{ticker}_research_fallback.json"
        fallback_path.parent.mkdir(exist_ok=True)
        fallback_path.write_text(json.dumps(research_results, indent=2))
        print(f"      Synthesis failed: {exc}")
        print(f"      Raw research results saved to {fallback_path}")
        sys.exit(1)

    # Step 4: PDF
    print(f"\n[4/4] Generating PDF report...")
    output_path = generate_report(synthesis_data, research_results)

    print(f"\nDone. Report saved to: {output_path}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python main.py TICKER")
        sys.exit(1)
    main(sys.argv[1])
