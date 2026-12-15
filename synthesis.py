import json
import sys

import anthropic

_MODEL = "claude-sonnet-4-6"
_MAX_TOKENS = 4096


def _build_prompt(
    ticker: str,
    company_name: str,
    research_results: list[dict],
    start_date: str,
    end_date: str,
) -> str:
    n = len(research_results)
    results_json = json.dumps(research_results, indent=2)
    return (
        f"You are a senior equity research analyst writing a briefing on what drives "
        f"{ticker}'s stock price.\n\n"
        f"Below are {n} significant single-day price moves over the past 3 years, each "
        f"with a researched explanation:\n\n"
        f"{results_json}\n\n"
        "Your task:\n"
        "1. Group these events by their driver category. Merge near-duplicate categories "
        "(e.g. \"iPhone demand concerns\" and \"iPhone unit miss\" → single category).\n"
        "2. Rank categories by how frequently they drove significant moves.\n"
        "3. For each category, select 2-3 of the most illustrative examples.\n"
        "4. Write a 2-3 sentence executive summary of what this stock truly trades on.\n\n"
        "Respond in JSON only, no markdown, no preamble:\n"
        "{{\n"
        f'  "ticker": "{ticker}",\n'
        f'  "company_name": "{company_name}",\n'
        f'  "period": "{start_date} to {end_date}",\n'
        f'  "total_significant_moves": {n},\n'
        '  "executive_summary": "<2-3 sentences>",\n'
        '  "drivers": [\n'
        '    {{\n'
        '      "rank": 1,\n'
        '      "category": "<merged driver category>",\n'
        '      "event_count": <number of events in this category>,\n'
        '      "description": "<1-2 sentences explaining why this driver matters>",\n'
        '      "examples": [\n'
        '        {{\n'
        '          "date": "YYYY-MM-DD",\n'
        '          "return_pct": <float>,\n'
        '          "headline": "<one sentence>",\n'
        '          "details": "<2-3 sentences>"\n'
        '        }}\n'
        '      ]\n'
        '    }}\n'
        '  ]\n'
        '}}'
    )


def _call_once(client: anthropic.Anthropic, prompt: str) -> dict:
    response = client.messages.create(
        model=_MODEL,
        max_tokens=_MAX_TOKENS,
        messages=[{"role": "user", "content": prompt}],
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


def synthesize(
    ticker: str,
    company_name: str,
    research_results: list[dict],
    start_date: str,
    end_date: str,
) -> dict:
    prompt = _build_prompt(ticker, company_name, research_results, start_date, end_date)
    client = anthropic.Anthropic()
    for attempt in range(2):
        try:
            return _call_once(client, prompt)
        except (anthropic.APIError, ValueError, json.JSONDecodeError) as exc:
            if attempt == 0:
                print(f"  [synthesis] attempt 1 failed ({type(exc).__name__}: {exc}), retrying...")
            else:
                raise ValueError("Synthesis failed after 2 attempts") from exc
    raise ValueError("Synthesis failed: no result returned")


if __name__ == "__main__":
    import yfinance as yf

    if len(sys.argv) < 3:
        print("Usage: python synthesis.py TICKER research_results.json")
        sys.exit(1)

    ticker = sys.argv[1]
    results_path = sys.argv[2]

    with open(results_path) as f:
        research_results = json.load(f)

    info = yf.Ticker(ticker).info
    company_name = info.get("longName", ticker)

    dates = [r["date"] for r in research_results]
    start_date = min(dates)
    end_date = max(dates)

    print(f"Synthesizing {len(research_results)} research results for {ticker}...\n")
    result = synthesize(ticker, company_name, research_results, start_date, end_date)
    print(json.dumps(result, indent=2))
