#!/usr/bin/env python3
"""Fetch bounded five-day NRT samples from the three VIIRS FIRMS streams.

Credential comes only from FIRMS_MAP_KEY in the environment. It is never
printed or persisted. Each source is written separately; no cross-sensor
matching/deduplication or conversion of missing rows to zero is performed.
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

import requests

key = os.environ.get("FIRMS_MAP_KEY")
if not key:
    raise SystemExit("FIRMS_MAP_KEY is required in the environment")
root = Path(__file__).resolve().parents[1] / "raw"
root.mkdir(parents=True, exist_ok=True)

for source in ("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT"):
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{source}/95,-12,142,7/5"
    try:
        response = requests.get(url, timeout=60)
    except requests.RequestException as exc:
        raise SystemExit(f"FIRMS {source} request failed ({type(exc).__name__}); details redacted") from None
    if response.status_code != 200:
        raise SystemExit(f"FIRMS {source} request failed with HTTP {response.status_code}; response redacted")
    text = response.text
    if not text.startswith("latitude,longitude,"):
        raise SystemExit(f"FIRMS {source} response schema mismatch; body redacted")
    filename = f"firms_{source.lower()}_recent.csv"
    out = root / filename
    out.write_text(text, encoding="utf-8", newline="")
    rows = list(csv.DictReader(text.splitlines()))
    dates = sorted({row.get("acq_date", "") for row in rows if row.get("acq_date")})
    print(f"{source}: detections={len(rows)} bytes={out.stat().st_size} dates={dates[0] if dates else 'none'}..{dates[-1] if dates else 'none'}")
