#!/usr/bin/env python3
"""Transcribe a Jeopardy episode with word-level timestamps using Whisper.

Usage:
    python transcribe.py j20011015

Run remove_commercials.py first so the transcript is built from the
commercial-free video. processed/ is checked before raw/.

Outputs: pipeline/transcripts/j20011015.json

Requires: pip install openai-whisper
The first run downloads the model (~3 GB for large-v3).
"""
import sys
import json
from pathlib import Path
from typing import Optional

RAW_DIR = Path(__file__).parent / "raw"
PROCESSED_DIR = Path(__file__).parent / "processed"
TRANSCRIPT_DIR = Path(__file__).parent / "transcripts"


def find_episode(archive_id: str) -> Optional[Path]:
    # Prefer processed/ (commercial-free) so timestamps align with the trimmed video.
    for candidate in [
        PROCESSED_DIR / f"{archive_id}.mp4",
        RAW_DIR / f"{archive_id}.mp4",
        RAW_DIR / f"{archive_id}.mpg",
    ]:
        if candidate.exists():
            return candidate
    return None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    archive_id = sys.argv[1]
    TRANSCRIPT_DIR.mkdir(exist_ok=True)

    episode_path = find_episode(archive_id)
    if episode_path is None:
        print(f"Episode not found for id: {archive_id}")
        print(f"Run first: python remove_commercials.py {archive_id} [break timestamps]")
        sys.exit(1)

    out_path = TRANSCRIPT_DIR / f"{archive_id}.json"
    if out_path.exists():
        print(f"Transcript already exists: {out_path}")
        return

    import whisper

    model_name = "large-v3"
    print(f"Loading Whisper model ({model_name})…")
    model = whisper.load_model(model_name)

    print(f"Transcribing {episode_path} — this takes several minutes…")
    result = model.transcribe(
        str(episode_path),
        word_timestamps=True,
        language="en",
        verbose=False,
        condition_on_previous_text=False,  # more robust for noisy TV audio
    )

    # Flatten to a simple word list: [{word, start, end}, ...]
    words = []
    for seg in result["segments"]:
        for w in seg.get("words", []):
            words.append({
                "word": w["word"].strip(),
                "start": round(w["start"], 3),
                "end": round(w["end"], 3),
            })

    output = {
        "archive_id": archive_id,
        "text": result["text"],
        "words": words,
        "segments": result["segments"],
    }

    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"Transcript saved: {out_path}")
    print(f"  {len(words)} words across {len(result['segments'])} segments")


if __name__ == "__main__":
    main()
