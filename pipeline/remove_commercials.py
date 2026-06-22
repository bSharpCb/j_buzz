#!/usr/bin/env python3
"""Remove commercials from a Jeopardy episode using user-provided timestamps.

Usage:
    python remove_commercials.py <episode_id> [break_start-break_end ...]

Each break argument is a start-end pair in MM:SS or H:MM:SS format:
    python remove_commercials.py j20011015 12:30-15:45 27:00-30:15 42:30-45:00

With no break arguments the raw video is re-encoded to MP4 without cuts.

Inputs:
    pipeline/raw/<episode_id>.<ext>

Outputs:
    pipeline/processed/<episode_id>.mp4   — commercial-free video
"""
import sys
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

RAW_DIR = Path(__file__).parent / "raw"
PROCESSED_DIR = Path(__file__).parent / "processed"

# Guard: don't keep a Jeopardy segment shorter than this
MIN_KEEP_SEC = 30


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    episode_id = sys.argv[1]
    break_args = sys.argv[2:]

    PROCESSED_DIR.mkdir(exist_ok=True)

    input_path = _find_raw_episode(episode_id)
    if input_path is None:
        print(f"Raw episode not found in pipeline/raw/ for id: {episode_id}")
        sys.exit(1)

    out_video = PROCESSED_DIR / f"{episode_id}.mp4"
    if out_video.exists():
        print(f"Already processed: {out_video}")
        return

    if not break_args:
        print("No commercial breaks provided — encoding full episode to MP4")
        encode_full(input_path, out_video)
        print(f"\nSaved: {out_video}")
        return

    commercials = []
    for arg in break_args:
        try:
            commercials.append(parse_break(arg))
        except ValueError as e:
            print(f"Invalid timestamp pair '{arg}': {e}")
            sys.exit(1)

    total_duration = get_duration(input_path)
    keep_segments = invert_commercials(commercials, total_duration)

    print(f"Commercial breaks to cut ({len(commercials)}):")
    for start, end in commercials:
        print(f"  cut  {fmt(start)} – {fmt(end)}  ({end - start:.0f}s)")
    print(f"\nKeeping {len(keep_segments)} segment(s):")
    for start, end in keep_segments:
        print(f"  keep {fmt(start)} – {fmt(end)}  ({end - start:.0f}s)")

    stitch_segments(input_path, keep_segments, out_video)
    print(f"\nSaved: {out_video}")
    print(f"Output duration: {fmt(get_duration(out_video))}")


# ---------------------------------------------------------------------------
# Timestamp parsing
# ---------------------------------------------------------------------------

def parse_timestamp(s: str) -> float:
    """Parse HH:MM:SS, MM:SS, or bare seconds into float seconds."""
    parts = s.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    elif len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(s)


def parse_break(arg: str) -> tuple:
    """Parse a 'start-end' pair, e.g. '12:30-15:45'."""
    if "-" not in arg:
        raise ValueError("expected 'start-end' format")
    start_str, end_str = arg.split("-", 1)
    start = parse_timestamp(start_str)
    end = parse_timestamp(end_str)
    if end <= start:
        raise ValueError(f"end ({end_str}) must be after start ({start_str})")
    return (start, end)


# ---------------------------------------------------------------------------
# Segment math
# ---------------------------------------------------------------------------

def invert_commercials(commercials: list, total_duration: float) -> list:
    """Return the non-commercial time segments."""
    cuts = sorted(commercials)
    keep = []
    cursor = 0.0
    for start, end in cuts:
        if start - cursor >= MIN_KEEP_SEC:
            keep.append((cursor, start))
        cursor = end
    if total_duration - cursor >= MIN_KEEP_SEC:
        keep.append((cursor, total_duration))
    return keep


# ---------------------------------------------------------------------------
# ffmpeg helpers
# ---------------------------------------------------------------------------

def _find_raw_episode(episode_id: str) -> Optional[Path]:
    for ext in (".mpg", ".mp4", ".mkv", ".avi"):
        p = RAW_DIR / f"{episode_id}{ext}"
        if p.exists():
            return p
    return None


def get_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def encode_full(input_path: Path, out_path: Path):
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(input_path),
            "-map", "0:v:0", "-map", "0:a:0",
            "-c:v", "libx264", "-crf", "22", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k", "-ac", "2",
            "-movflags", "+faststart",
            str(out_path),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def stitch_segments(input_path: Path, segments: list, out_path: Path):
    """Encode each keep segment, then concat into the final MP4."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        part_paths = []

        for i, (start, end) in enumerate(segments):
            part = tmp / f"part_{i:03d}.mp4"
            print(f"  Encoding segment {i+1}/{len(segments)}: {fmt(start)}–{fmt(end)}")
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", str(input_path),
                    "-ss", str(start), "-to", str(end),
                    "-map", "0:v:0", "-map", "0:a:0",
                    "-c:v", "libx264", "-crf", "22", "-preset", "fast",
                    "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                    str(part),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            part_paths.append(part)

        concat_list = tmp / "concat.txt"
        concat_list.write_text("\n".join(f"file '{p}'" for p in part_paths) + "\n")

        print("  Concatenating segments…")
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", str(concat_list),
                "-c", "copy",
                "-movflags", "+faststart",
                str(out_path),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


def fmt(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


if __name__ == "__main__":
    main()
