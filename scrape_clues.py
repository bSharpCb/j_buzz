#!/usr/bin/env python3
"""
Scrape buzzer-eligible Jeopardy! clues from J-Archive season 42.

Collects every standard clue from the Jeopardy! and Double Jeopardy! rounds,
excluding:
  - Final Jeopardy (no buzzer)
  - Daily Doubles (no competitive buzz-in)
  - Media clues (image / audio / video attachments)
  - Empty / unrevealed clues

Writes the result to clues.json next to this script.
"""

import json
import os
import re
import sys
import time

import requests
from bs4 import BeautifulSoup

SEASON_URL = "https://j-archive.com/showseason.php?season=42"
GAME_URL = "https://j-archive.com/showgame.php?game_id={gid}"
HEADERS = {
    "User-Agent": "j_buzzer reaction-trainer dataset builder (personal, low-volume)"
}
REQUEST_DELAY = 1.5          # seconds between game fetches (be polite)
MAX_RETRIES = 3
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clues.json")

ROUNDS = [
    ("jeopardy_round", "J", "Jeopardy!"),
    ("double_jeopardy_round", "DJ", "Double Jeopardy!"),
]
CLUE_ID_RE = re.compile(r"^clue_(J|DJ)_(\d)_(\d)$")
TITLE_RE = re.compile(r"Show #(\d+),\s*aired\s*(\d{4}-\d{2}-\d{2})")
MEDIA_RE = re.compile(r"/media/")


def fetch(url):
    """GET with simple retry + backoff. Returns response text or raises."""
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            return resp.text
        except Exception as e:  # noqa: BLE001 - want to retry on anything transient
            last_err = e
            time.sleep(2 * attempt)
    raise RuntimeError(f"failed to fetch {url}: {last_err}")


def get_game_ids():
    html = fetch(SEASON_URL)
    ids = {int(m) for m in re.findall(r"showgame\.php\?game_id=(\d+)", html)}
    return sorted(ids)


def parse_game(html, game_id):
    """Return a list of clue records for one game page."""
    soup = BeautifulSoup(html, "html.parser")

    show_number, air_date = None, None
    if soup.title and soup.title.string:
        m = TITLE_RE.search(soup.title.string)
        if m:
            show_number = int(m.group(1))
            air_date = m.group(2)

    records = []
    for round_div_id, round_code, round_name in ROUNDS:
        round_div = soup.find(id=round_div_id)
        if round_div is None:
            continue

        categories = [
            c.get_text(strip=True)
            for c in round_div.find_all("td", class_="category_name")
        ]

        for cell in round_div.find_all("td", class_="clue_text"):
            cid = cell.get("id", "")
            m = CLUE_ID_RE.match(cid)  # excludes "_r" response cells and Final J
            if not m:
                continue

            col = int(m.group(2))  # 1-6
            # row = int(m.group(3))  # 1-5 (not needed; value comes from header)

            clue_text = cell.get_text(" ", strip=True)
            if not clue_text:
                continue  # unrevealed

            if cell.find("a", href=MEDIA_RE):
                continue  # media clue (image/audio/video)

            clue_td = cell.find_parent("td", class_="clue")
            if clue_td is None:
                continue
            if clue_td.find("td", class_="clue_value_daily_double"):
                continue  # Daily Double - no buzzer

            value_cell = clue_td.find("td", class_="clue_value")
            if value_cell is None:
                continue
            value = int(re.sub(r"[^\d]", "", value_cell.get_text()) or 0)
            if value == 0:
                continue

            resp_cell = soup.find(id=cid + "_r")
            answer = ""
            if resp_cell is not None:
                em = resp_cell.find("em", class_="correct_response")
                if em is not None:
                    answer = em.get_text(strip=True)
            if not answer:
                continue

            category = categories[col - 1] if 0 <= col - 1 < len(categories) else ""
            if not category:
                continue

            records.append({
                "category": category,
                "clue": clue_text,
                "answer": answer,
                "value": value,
                "round": round_name,
                "show_number": show_number,
                "air_date": air_date,
                "game_id": game_id,
            })

    return records


def write_output(records):
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)


def main():
    print("Fetching season 42 game list...")
    game_ids = get_game_ids()
    print(f"Found {len(game_ids)} games.\n")

    all_records = []
    failures = []
    try:
        for i, gid in enumerate(game_ids, 1):
            try:
                html = fetch(GAME_URL.format(gid=gid))
                recs = parse_game(html, gid)
                all_records.extend(recs)
                print(f"  [{i}/{len(game_ids)}] game {gid}: +{len(recs)} clues "
                      f"(total {len(all_records)})")
            except Exception as e:  # noqa: BLE001
                failures.append((gid, str(e)))
                print(f"  [{i}/{len(game_ids)}] game {gid}: ERROR {e}", file=sys.stderr)

            # checkpoint periodically so a late crash doesn't lose everything
            if i % 20 == 0:
                write_output(all_records)

            time.sleep(REQUEST_DELAY)
    finally:
        write_output(all_records)

    print(f"\nDone. {len(all_records)} clues written to {OUT_PATH}")
    if failures:
        print(f"{len(failures)} games failed: {[g for g, _ in failures]}")


if __name__ == "__main__":
    main()
