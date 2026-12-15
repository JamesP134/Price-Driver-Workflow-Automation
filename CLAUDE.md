# Stock Price Driver Agent

## Overview

An agentic pipeline that takes a stock ticker and identifies what drives its price. Instead of assuming earnings or revenue matter, the agent finds days with abnormally large price moves, researches what caused each one, and aggregates the results into a ranked report of the stock's true price drivers — with concrete examples.

## Architecture

The system uses a Python orchestrator that coordinates three stages: data retrieval, parallel research, and synthesis. The final output is a polished PDF report.

```
Input: ticker (e.g. "AAPL")
  │
  ▼
┌─────────────────────────────────┐
│  Step 1: Price Data (no LLM)    │
│  - Pull 3 years daily prices    │
│    via yfinance                 │
│  - Compute daily returns        │
│  - Compute rolling stdev        │
│  - Flag top 15 moves by         │
│    magnitude (> ~2 stdev)       │
│  - Output: list of {date,       │
│    return%, direction}          │
└─────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────┐
│  Step 2: Research (parallel)    │
│  - 15 async Claude API calls    │
│  - Each call has web_search     │
│    enabled                      │
│  - Each researches one date:    │
│    "On [date], [TICKER] moved   │
│     [+/-X%]. What caused this?" │
│  - Each returns structured JSON │
│    {date, return, driver,       │
│     summary, details}           │
│  - All 15 run concurrently      │
└─────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────┐
│  Step 3: Synthesis (one call)   │
│  - Receives all 15 research     │
│    results                      │
│  - Groups by driver category    │
│  - Ranks by frequency           │
│  - Writes structured report     │
│    content with examples        │
└─────────────────────────────────┘
  │
  ▼
┌─────────────────────────────────┐
│  Step 4: PDF Generation         │
│  - Render HTML template with    │
│    synthesis data                │
│  - Convert to PDF via           │
│    weasyprint                   │
│  - Save to output/              │
└─────────────────────────────────┘
  │
  ▼
Output: output/{TICKER}_price_drivers.pdf
```

## File Structure

```
stock-driver-agent/
├── CLAUDE.md              # This file
├── main.py                # Orchestrator — entry point
├── price_data.py          # Step 1: yfinance data + significant move detection
├── research.py            # Step 2: parallel Claude API calls with web search
├── synthesis.py           # Step 3: synthesis Claude API call
├── report.py              # Step 4: HTML → PDF rendering
├── template.html          # Report HTML/CSS template
├── requirements.txt       # Python dependencies
└── output/                # Generated PDFs land here
```

## Dependencies

```
yfinance
anthropic
weasyprint
asyncio (stdlib)
jinja2
```

## Key Design Decisions

### Significant Move Detection

- Pull 3 years of daily adjusted close prices via yfinance
- Compute daily log returns
- Compute trailing 60-day rolling standard deviation for each day
- A "significant move" = absolute return exceeds 2x the trailing stdev on that day
- Rank all significant moves by absolute return magnitude
- Take the top 15
- This approach adapts to the stock's own volatility: a 3% move on KO is significant, a 3% move on TSLA is not

### Research Sub-Agents

Each of the 15 research calls uses Claude (claude-sonnet-4-6) with the web_search tool enabled. The prompt for each:

```
You are a financial research analyst. On {date}, {ticker} ({company_name}) stock
moved {return}% in a single day. This is a statistically significant move.

Search for news, earnings reports, analyst actions, or any other events on or
immediately before {date} that explain this move.

Respond in JSON only, no markdown, no preamble:
{{
  "date": "{date}",
  "return_pct": {return},
  "driver_category": "<a short category label — generate organically based on
    what actually happened, e.g. 'AI capex guidance', 'iPhone unit miss',
    'FDA approval', 'tariff announcement'>",
  "headline": "<one-sentence summary of what happened>",
  "details": "<2-3 sentences with specifics: numbers, quotes, context>"
}}
```

Key choices:
- Use claude-sonnet-4-6 for research calls (fast, cheap, good enough for news lookup)
- Driver categories are generated organically per stock — not from a fixed taxonomy
- All 15 calls fire concurrently via asyncio + httpx or the anthropic async client
- Timeout: 30 seconds per call, retry once on failure

### Synthesis Agent

One Claude call (claude-sonnet-4-6) that receives all 15 research results and produces the final ranking. The prompt:

```
You are a senior equity research analyst writing a briefing on what drives
{ticker}'s stock price.

Below are {n} significant single-day price moves over the past 3 years, each
with a researched explanation:

{research_results_json}

Your task:
1. Group these events by their driver category. Merge near-duplicate categories
   (e.g. "iPhone demand concerns" and "iPhone unit miss" → single category).
2. Rank categories by how frequently they drove significant moves.
3. For each category, select 2-3 of the most illustrative examples.
4. Write a 2-3 sentence executive summary of what this stock truly trades on.

Respond in JSON only, no markdown, no preamble:
{{
  "ticker": "{ticker}",
  "company_name": "{company_name}",
  "period": "{start_date} to {end_date}",
  "total_significant_moves": {n},
  "executive_summary": "<2-3 sentences>",
  "drivers": [
    {{
      "rank": 1,
      "category": "<merged driver category>",
      "event_count": <number of events in this category>,
      "description": "<1-2 sentences explaining why this driver matters>",
      "examples": [
        {{
          "date": "YYYY-MM-DD",
          "return_pct": <float>,
          "headline": "<one sentence>",
          "details": "<2-3 sentences>"
        }}
      ]
    }}
  ]
}}
```

### PDF Report Design

The report should look like a professional equity research note:

- **Header**: ticker, company name, report title ("Price Driver Analysis"), date generated, period covered
- **Executive summary**: 2-3 sentences on what truly drives the stock
- **Driver rankings**: numbered sections, each with:
  - Driver category name and frequency (e.g. "AI Capex Guidance — 5 of 15 events")
  - Short description of why this driver matters
  - Example events in a clean table or card layout: date, return, what happened
- **Appendix**: full table of all 15 events sorted by date
- **Styling**: clean, minimal, professional. Dark headers, good spacing, readable fonts. Think Bridgewater daily observations, not a PowerPoint deck.

Use Jinja2 to template the HTML, then WeasyPrint to convert to PDF.

### Error Handling

- If yfinance returns no data for a ticker, exit with a clear error message
- If a research sub-agent fails or times out, log it and continue with the remaining results. The synthesis step works with however many come back (minimum 5 to produce a useful report, otherwise error out)
- If the synthesis call fails, retry once. If it fails again, save the raw research results as a JSON fallback
- All Claude API calls should have sensible max_tokens limits (1024 for research, 2048 for synthesis)

### Environment

- Python 3.10+
- Anthropic API key set as ANTHROPIC_API_KEY environment variable
- Run: `python main.py AAPL`

## Usage

```bash
# Install dependencies
pip install -r requirements.txt

# Run the agent
python main.py AAPL

# Output will be saved to output/AAPL_price_drivers.pdf
```

## Future Extensions (not in scope now)

- Add directional analysis: does capex UP move the stock UP or DOWN?
- Add co-movement analysis: what does the stock correlate with between catalysts (rates, oil, peer basket)?
- Refresh mode: re-run quarterly before earnings to update the driver ranking
- Multiple tickers: batch mode for screening a watchlist
- Interactive HTML output with charts showing the price moves
