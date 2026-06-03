#!/usr/bin/env python3
"""Fetch clue data for a Jeopardy episode from J! Archive.

Usage:
    python fetch_game_clues.py <game_id> <archive_id>

Example:
    python fetch_game_clues.py 4097 j20011015

Find the game_id by searching J! Archive:
    https://j-archive.com/search.php?search=game%3A2001-10-15

Outputs: pipeline/game_clues/j20011015.json
"""
import sys
import json
import re
import time
import requests
from pathlib import Path

CLUES_DIR = Path(__file__).parent / "game_clues"
JARCHIVE_BASE = "https://j-archive.com"


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    game_id = sys.argv[1]
    archive_id = sys.argv[2]
    CLUES_DIR.mkdir(exist_ok=True)

    out_path = CLUES_DIR / f"{archive_id}.json"
    if out_path.exists():
        print(f"Already fetched: {out_path}")
        return

    url = f"{JARCHIVE_BASE}/showgame.php?game_id={game_id}"
    print(f"Fetching {url}…")

    headers = {"User-Agent": "jeopardy-reaction-trainer/1.0 (personal use)"}
    r = requests.get(url, headers=headers, timeout=30)
    r.raise_for_status()

    clues = parse_game_page(r.text)
    print(f"Parsed {len(clues)} clues")

    with open(out_path, "w") as f:
        json.dump(clues, f, indent=2)

    print(f"Saved: {out_path}")


def parse_game_page(html):
    """Extract clue data from a J! Archive game page."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    clues = []

    # J! Archive layout: rounds are in divs with ids like "jeopardy_round", "double_jeopardy_round"
    for round_div in soup.find_all("div", id=re.compile(r"(double_)?jeopardy_round")):
        round_name = "Double Jeopardy!" if "double" in round_div.get("id", "") else "Jeopardy!"

        # Categories are in the header row
        category_els = round_div.find_all("td", class_="category_name")
        categories = [el.get_text(strip=True) for el in category_els]

        # Clues are in td.clue cells — 6 categories × 5 values = 30 per round
        clue_cells = round_div.find_all("td", class_="clue")

        for i, cell in enumerate(clue_cells):
            col = i % 6  # which category column (0-5)
            category = categories[col] if col < len(categories) else ""

            clue_text_el = cell.find("td", class_="clue_text")
            if not clue_text_el:
                continue
            clue_text = clue_text_el.get_text(separator=" ", strip=True)

            # Answer is inside a div that's toggled on mouseover
            answer_el = cell.find("em", class_="correct_response")
            if not answer_el:
                # Try alternate markup
                answer_el = cell.find("em")
            answer = answer_el.get_text(strip=True) if answer_el else ""

            # Value from the clue order cell
            value_el = cell.find("td", class_="clue_value")
            if not value_el:
                value_el = cell.find("td", class_="clue_value_daily_double")
            value_text = value_el.get_text(strip=True) if value_el else ""
            value = int(re.sub(r"[^0-9]", "", value_text)) if re.search(r"\d", value_text) else 0

            if clue_text:
                clues.append({
                    "category": category,
                    "clue": clue_text,
                    "answer": answer,
                    "value": value,
                    "round": round_name,
                })

    return clues


if __name__ == "__main__":
    main()
