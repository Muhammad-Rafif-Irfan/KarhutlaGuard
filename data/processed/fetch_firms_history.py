#!/usr/bin/env python3
"""Fetch historical NASA FIRMS VIIRS_NOAA20_SP detections in resumable 10-day chunks.

Credential comes strictly from FIRMS_MAP_KEY in the environment. It is never
printed, logged, or persisted to disk. Missing chunks are never turned into zero
observations by this script.
"""
from __future__ import annotations

import argparse
import csv
import os
import time
from datetime import date, timedelta
from pathlib import Path

import requests

DEFAULT_SOURCE = "VIIRS_NOAA20_SP"
DEFAULT_BBOX = "95,-12,142,7"
MAX_DAY_RANGE = 5


def iter_date_chunks(start: date, end: date, max_days: int = MAX_DAY_RANGE) -> list[tuple[date, int]]:
    """Return inclusive `(chunk_start, day_range)` covering `[start, end]`."""
    if start > end:
        raise ValueError("start date must be <= end date")
    if max_days < 1 or max_days > MAX_DAY_RANGE:
        raise ValueError(f"max_days must be between 1 and {MAX_DAY_RANGE}")
    chunks: list[tuple[date, int]] = []
    cur = start
    while cur <= end:
        remaining = (end - cur).days + 1
        span = min(max_days, remaining)
        chunks.append((cur, span))
        cur += timedelta(days=span)
    return chunks


def fetch_chunk(
    key: str,
    source: str,
    bbox: str,
    chunk_start: date,
    day_range: int,
    out_path: Path,
    timeout: int = 90,
) -> tuple[int, int]:
    """Fetch one FIRMS area CSV chunk and return `(row_count, byte_size)`."""
    url = (
        f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
        f"{key}/{source}/{bbox}/{day_range}/{chunk_start.isoformat()}"
    )
    try:
        response = requests.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise SystemExit(
            f"FIRMS {source} {chunk_start} failed ({type(exc).__name__}); details redacted"
        ) from None
    if response.status_code != 200:
        raise SystemExit(
            f"FIRMS {source} {chunk_start} failed with HTTP {response.status_code}; body redacted"
        )
    text = response.text
    if not text.startswith("latitude,longitude,"):
        raise SystemExit(f"FIRMS {source} {chunk_start} schema mismatch; body redacted")
    out_path.write_text(text, encoding="utf-8", newline="")
    rows = sum(1 for _ in csv.DictReader(text.splitlines()))
    return rows, out_path.stat().st_size


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2024-01-01", help="Start date YYYY-MM-DD (inclusive).")
    parser.add_argument("--end", default="2025-12-31", help="End date YYYY-MM-DD (inclusive).")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="FIRMS source (default: VIIRS_NOAA20_SP).")
    parser.add_argument("--bbox", default=DEFAULT_BBOX, help="west,south,east,north bbox.")
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parents[1] / "raw" / "firms_history"),
        help="Output directory for raw 10-day chunk CSVs.",
    )
    parser.add_argument("--sleep", type=float, default=0.5, help="Delay seconds between requests.")
    args = parser.parse_args(argv)

    key = os.environ.get("FIRMS_MAP_KEY")
    if not key:
        raise SystemExit("FIRMS_MAP_KEY is required in the environment")

    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    chunks = iter_date_chunks(start, end, MAX_DAY_RANGE)
    total_rows = 0
    skipped = 0

    for idx, (chunk_start, span) in enumerate(chunks, start=1):
        chunk_end = chunk_start + timedelta(days=span - 1)
        fname = f"firms_{args.source.lower()}_{chunk_start.isoformat()}_{chunk_end.isoformat()}.csv"
        out_path = out_dir / fname
        if out_path.exists() and out_path.stat().st_size > 0:
            head = out_path.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
            if head and head[0].startswith("latitude,longitude,"):
                skipped += 1
                continue
        rows, size = fetch_chunk(key, args.source, args.bbox, chunk_start, span, out_path)
        total_rows += rows
        print(f"[{idx}/{len(chunks)}] {fname}: detections={rows} bytes={size}")
        if idx < len(chunks) and args.sleep > 0:
            time.sleep(args.sleep)

    print(f"done: chunks={len(chunks)} skipped_existing={skipped} new_detections={total_rows}")


if __name__ == "__main__":
    main()
