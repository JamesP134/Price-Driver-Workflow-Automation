import asyncio
import json
import sys

import anthropic
import yfinance as yf

from price_data import get_significant_moves

_TOOL = {"type": "web_search_20250305", "name": "web_search"}
_MODEL = "claude-sonnet-4-6"
_MAX_TOKENS = 1024
_TIMEOUT = 30.0
_MIN_RESULTS = 5


def _build_prompt(ticker: str, company_name: str, move: dict) -> str:
    date = move["date"]
    return_pct = move["return_pct"]
    return (
        f"You are a financial research analyst. On {date}, {ticker} ({company_name}) stock "
        f"moved {return_pct:+.2f}% in a single day. This is a statistically significant move.\n\n"
        f"Search for news, earnings reports, analyst actions, or any other events on or "
        f"immediately before {date} that explain this move.\n\n"
        "Respond in JSON only, no markdown, no preamble:\n"
        "{\n"
        f'  "date": "{date}",\n'
        f'  "return_pct": {return_pct},\n'
        '  "driver_category": "<a short category label — generate organically based on '
        "what actually happened, e.g. 'AI capex guidance', 'iPhone unit miss', "
        "'FDA approval', 'tariff announcement'>\",\n"
        '  "headline": "<one-sentence summary of what happened>",\n'
        '  "details": "<2-3 sentences with specifics: numbers, quotes, context>"\n'
        "}"
    )


async def _call_once(client: anthropic.AsyncAnthropic, prompt: str) -> dict:
    response = await asyncio.wait_for(
        client.messages.create(
            model=_MODEL,
            max_tokens=_MAX_TOKENS,
            tools=[_TOOL],
            messages=[{"role": "user", "content": prompt}],
        ),
        timeout=_TIMEOUT,
    )
    text = next(
        (block.text for block in response.content if block.type == "text"),
        None,
    )
    if text is None:
        raise ValueError("No text block in response")
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0].strip()
    return json.loads(text)


async def _research_one(
    client: anthropic.AsyncAnthropic,
    ticker: str,
    company_name: str,
    move: dict,
) -> dict | None:
    prompt = _build_prompt(ticker, company_name, move)
    for attempt in range(2):
        try:
            return await _call_once(client, prompt)
        except (asyncio.TimeoutError, anthropic.APIError, ValueError, json.JSONDecodeError) as exc:
            if attempt == 0:
                print(f"  [research] {move['date']} attempt 1 failed ({type(exc).__name__}: {exc}), retrying...")
            else:
                print(f"  [research] {move['date']} failed after 2 attempts, skipping.")
    return None


async def research_moves(ticker: str, moves: list[dict]) -> list[dict]:
    info = yf.Ticker(ticker).info
    company_name = info.get("longName", ticker)

    print(f"Researching {len(moves)} significant moves for {ticker} ({company_name})...")

    client = anthropic.AsyncAnthropic()
    raw = await asyncio.gather(*[_research_one(client, ticker, company_name, m) for m in moves])

    successful = [r for r in raw if r is not None]
    n_failed = len(moves) - len(successful)
    if n_failed:
        print(f"  {n_failed} move(s) failed research and were skipped.")

    if len(successful) < _MIN_RESULTS:
        raise ValueError(
            f"Only {len(successful)} research results succeeded (need at least {_MIN_RESULTS}). "
            "Cannot produce a useful report."
        )

    print(f"  Research complete: {len(successful)}/{len(moves)} moves resolved.")
    return successful


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    print(f"\nFetching significant price moves for {ticker}...\n")
    moves = get_significant_moves(ticker)
    results = asyncio.run(research_moves(ticker, moves))
    print(f"\n{len(results)} research results:\n")
    for r in results:
        print(json.dumps(r, indent=2))
        print()
