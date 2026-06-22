#!/usr/bin/env python3
"""Match J! Archive clues to Whisper transcript timestamps and extract video clips.

Usage:
    python extract_clips.py <archive_id> [--min-score 0.55]

Example:
    python extract_clips.py j20011015

Prerequisites:
    python download_episode.py j20011015
    python transcribe.py j20011015
    python fetch_game_clues.py <game_id> j20011015

Outputs:
    clips/<archive_id>_<index>.mp4        — the video clip
    clips/<archive_id>_<index>.json       — sidecar metadata
"""
import sys
import json
import re
import subprocess
import argparse
from pathlib import Path
from typing import Optional

RAW_DIR = Path(__file__).parent / "raw"
PROCESSED_DIR = Path(__file__).parent / "processed"
TRANSCRIPT_DIR = Path(__file__).parent / "transcripts"
CLUES_DIR = Path(__file__).parent / "game_clues"
CLIPS_DIR = Path(__file__).parent.parent / "clips"


def find_episode(archive_id: str) -> Optional[Path]:
    for candidate in [
        PROCESSED_DIR / f"{archive_id}.mp4",
        RAW_DIR / f"{archive_id}.mp4",
        RAW_DIR / f"{archive_id}.mpg",
    ]:
        if candidate.exists():
            return candidate
    return None

# Seconds of context to include before/after the host's reading
PAD_BEFORE = 0.8   # board reveal / camera cut before host speaks
PAD_AFTER = 0.5    # let the last syllable ring out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_id", help="Archive.org episode ID, e.g. j20011015")
    parser.add_argument("--min-score", type=float, default=0.55,
                        help="Minimum fuzzy match score (0-1) to accept a clip (default 0.55)")
    args = parser.parse_args()

    archive_id = args.archive_id
    CLIPS_DIR.mkdir(exist_ok=True)

    transcript_path = TRANSCRIPT_DIR / f"{archive_id}.json"
    if not transcript_path.exists():
        print(f"Transcript not found: {transcript_path}")
        print(f"Run: python transcribe.py {archive_id}")
        sys.exit(1)

    clues_path = CLUES_DIR / f"{archive_id}.json"
    if not clues_path.exists():
        print(f"Clues not found: {clues_path}")
        print(f"Run: python fetch_game_clues.py <game_id> {archive_id}")
        sys.exit(1)

    episode_path = find_episode(archive_id)
    if episode_path is None:
        print(f"Episode not found in pipeline/processed/ or pipeline/raw/ for id: {archive_id}")
        sys.exit(1)

    with open(transcript_path) as f:
        transcript = json.load(f)
    words = transcript["words"]

    with open(clues_path) as f:
        clues = json.load(f)

    print(f"Matching {len(clues)} clues against {len(words)} transcript words…")

    from rapidfuzz import fuzz

    # Build a sliding-window text cache for efficiency
    # Each position i gives the concatenated text of words[i : i+window]
    results = []
    skipped = 0

    for clue_idx, clue in enumerate(clues):
        clue_text = normalize(clue["clue"])
        clue_words = clue_text.split()
        n = len(clue_words)

        best_score = 0.0
        best_start = 0.0
        best_end = 0.0

        # Slide window of size n over words
        for i in range(max(1, len(words) - n + 1)):
            window = words[i : i + n]
            window_text = " ".join(normalize(w["word"]) for w in window)
            score = fuzz.ratio(clue_text, window_text) / 100.0
            if score > best_score:
                best_score = score
                best_start = window[0]["start"]
                best_end = window[-1]["end"]

        if best_score < args.min_score:
            print(f"  [{clue_idx:03d}] SKIP  score={best_score:.2f}  {clue['clue'][:60]}")
            skipped += 1
            continue

        clip_start = max(0.0, best_start - PAD_BEFORE)
        clip_end = best_end + PAD_AFTER
        duration_ms = round((clip_end - clip_start) * 1000)

        clip_name = f"{archive_id}_{clue_idx:03d}"
        clip_path = CLIPS_DIR / f"{clip_name}.mp4"
        meta_path = CLIPS_DIR / f"{clip_name}.json"

        print(f"  [{clue_idx:03d}] {best_score:.2f}  {clip_start:.1f}s–{clip_end:.1f}s  {clue['clue'][:50]}")

        if not clip_path.exists():
            extract_clip(episode_path, clip_start, clip_end, clip_path)

        metadata = {
            "category": clue["category"],
            "clue": clue["clue"],
            "answer": clue["answer"],
            "value": clue.get("value", 0),
            "round": clue.get("round", ""),
            "clip": f"clips/{clip_name}.mp4",
            "duration_ms": duration_ms,
            "match_score": round(best_score, 3),
        }
        with open(meta_path, "w") as f:
            json.dump(metadata, f, indent=2)

        results.append(metadata)

    print(f"\nExtracted {len(results)} clips, skipped {skipped} (low match score)")
    print(f"Clips saved to: {CLIPS_DIR}")
    print(f"\nNext step: python build_video_clues.py")


def extract_clip(episode_path, start, end, out_path):
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-ss", str(start),
            "-to", str(end),
            "-i", str(episode_path),
            "-c:v", "libx264", "-crf", "22", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def normalize(text):
    """Lowercase and strip punctuation for fuzzy comparison."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


if __name__ == "__main__":
    main()
