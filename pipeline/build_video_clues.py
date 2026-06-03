#!/usr/bin/env python3
"""Build video_clues.js from all extracted clip sidecar JSON files.

Usage:
    python build_video_clues.py

Scans clips/*.json, assembles window.VIDEO_CLUES, and writes video_clues.js
next to index.html.

Run this after extract_clips.py whenever you add new clips.
"""
import json
from pathlib import Path

CLIPS_DIR = Path(__file__).parent.parent / "clips"
OUT_PATH = Path(__file__).parent.parent / "video_clues.js"


def main():
    meta_files = sorted(CLIPS_DIR.glob("*.json"))
    if not meta_files:
        print(f"No clip metadata found in {CLIPS_DIR}")
        print("Run: python extract_clips.py <archive_id>")
        return

    clues = []
    skipped = 0
    for mf in meta_files:
        data = json.loads(mf.read_text())
        # Verify the corresponding MP4 actually exists
        clip_path = Path(__file__).parent.parent / data["clip"]
        if not clip_path.exists():
            skipped += 1
            continue
        # Only keep fields the app needs
        clues.append({
            "category": data["category"],
            "clue": data["clue"],
            "answer": data["answer"],
            "clip": data["clip"],
            "duration_ms": data["duration_ms"],
        })

    js = "window.VIDEO_CLUES=" + json.dumps(clues, ensure_ascii=False) + ";\n"
    OUT_PATH.write_text(js)

    print(f"Wrote {len(clues)} clues to {OUT_PATH}")
    if skipped:
        print(f"Skipped {skipped} entries with missing MP4 files")


if __name__ == "__main__":
    main()
