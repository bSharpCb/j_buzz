#!/usr/bin/env python3
"""Download a Jeopardy episode from Archive.org.

Usage:
    python download_episode.py j20011015

The archive ID is the item identifier on archive.org, e.g.:
    https://archive.org/details/j20011015
"""
import sys
import subprocess
from pathlib import Path

RAW_DIR = Path(__file__).parent / "raw"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    archive_id = sys.argv[1]
    RAW_DIR.mkdir(exist_ok=True)

    out_path = RAW_DIR / f"{archive_id}.mp4"
    if out_path.exists():
        print(f"Already downloaded: {out_path}")
        return

    url = f"https://archive.org/details/{archive_id}"
    print(f"Downloading {archive_id} from Archive.org...")
    print(f"Source: {url}")

    # yt-dlp handles Archive.org natively and picks the best MP4 stream.
    result = subprocess.run(
        [
            "yt-dlp",
            "--format", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4",
            "--output", str(out_path),
            url,
        ],
        check=False,
    )

    if result.returncode != 0:
        # Fall back: try direct URL patterns Archive.org commonly uses
        print("yt-dlp failed, trying direct download...")
        _direct_download(archive_id, out_path)

    if out_path.exists():
        size_mb = out_path.stat().st_size / 1024 / 1024
        print(f"Saved: {out_path} ({size_mb:.0f} MB)")
    else:
        print("Download failed. Check the archive ID and try again.")
        sys.exit(1)


def _direct_download(archive_id, out_path):
    import requests

    # Archive.org items expose files at this endpoint
    meta_url = f"https://archive.org/metadata/{archive_id}/files"
    r = requests.get(meta_url, timeout=30)
    r.raise_for_status()
    files = r.json().get("result", [])

    # Pick the smallest MP4 (usually the H.264 encode, not MPEG-2)
    mp4s = [f for f in files if f.get("name", "").endswith(".mp4")]
    if not mp4s:
        print("No MP4 files found in this Archive.org item.")
        print("Available files:")
        for f in files:
            print(f"  {f.get('name')}")
        sys.exit(1)

    mp4s.sort(key=lambda f: int(f.get("size", 0)))
    chosen = mp4s[0]
    download_url = f"https://archive.org/download/{archive_id}/{chosen['name']}"
    print(f"Direct download: {download_url}")

    with requests.get(download_url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        downloaded = 0
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                f.write(chunk)
                downloaded += len(chunk)
                if total:
                    pct = downloaded / total * 100
                    print(f"\r  {pct:.0f}%  ({downloaded/1024/1024:.0f} / {total/1024/1024:.0f} MB)", end="", flush=True)
    print()


if __name__ == "__main__":
    main()
