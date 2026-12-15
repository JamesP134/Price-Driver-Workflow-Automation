import json
import os
import sys
from datetime import date as dt_date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader


def generate_report(
    synthesis: dict,
    research_results: list[dict],
    output_dir: str = "output",
) -> str:
    ticker = synthesis["ticker"]
    appendix = sorted(research_results, key=lambda r: r["date"])

    template_dir = Path(__file__).parent
    env = Environment(loader=FileSystemLoader(str(template_dir)))
    template = env.get_template("template.html")

    html_content = template.render(
        synthesis=synthesis,
        appendix=appendix,
        generated_date=dt_date.today().strftime("%B %d, %Y"),
    )

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"{ticker}_price_drivers.html")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    return output_path


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python report.py TICKER synthesis.json research_results.json")
        sys.exit(1)

    ticker = sys.argv[1]
    synthesis_path = sys.argv[2]
    research_path = sys.argv[3]

    with open(synthesis_path) as f:
        synthesis = json.load(f)
    with open(research_path) as f:
        research_results = json.load(f)

    path = generate_report(synthesis, research_results)
    print(f"Report saved to: {path}")
