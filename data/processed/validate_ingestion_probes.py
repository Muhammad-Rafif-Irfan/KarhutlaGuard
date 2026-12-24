#!/usr/bin/env python3
"""Validate bounded FIRMS and ERA5-Land sample artifacts without credentials."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import xarray as xr

ROOT = Path(__file__).resolve().parents[2]
manifest = json.loads((ROOT / "data/manifest.json").read_text())
datasets = {item["name"]: item for item in manifest["datasets"]}

firms_specs = [
    ("NASA FIRMS VIIRS SNPP Near Real-Time active-fire detections", "firms_viirs_snpp_nrt_recent.csv", 0, []),
    ("NASA FIRMS VIIRS NOAA-20 Near Real-Time active-fire detections", "firms_viirs_noaa20_nrt_recent.csv", 660, ["2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"]),
    ("NASA FIRMS VIIRS NOAA-21 Near Real-Time active-fire detections", "firms_viirs_noaa21_nrt_recent.csv", 709, ["2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"]),
]
for name, filename, expected_count, expected_dates in firms_specs:
    path = ROOT / "data/raw" / filename
    metadata = datasets[name]
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == expected_count == metadata["record_count"], (filename, len(rows))
    dates = sorted({r.get("acq_date", "") for r in rows if r.get("acq_date")})
    assert dates == expected_dates, (filename, dates)
    assert path.stat().st_size == metadata["file_bytes"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == metadata["sha256"]
    for row in rows:
        lat, lon = float(row["latitude"]), float(row["longitude"])
        assert -12 <= lat <= 7 and 95 <= lon <= 142, (filename, lat, lon)
    print(f"{metadata['product_version']} OK rows={len(rows)} dates={dates or 'none'} bytes={path.stat().st_size} sha256={metadata['sha256']}")

era_path = ROOT / "data/raw/era5land_probe_2024-01-01.nc"
era = datasets["Native ERA5-Land hourly reanalysis probe"]
assert hashlib.sha256(era_path.read_bytes()).hexdigest() == era["sha256"]
assert era_path.stat().st_size == era["file_bytes"]
with xr.open_dataset(era_path) as ds:
    assert dict(ds.sizes) == {"valid_time": 2, "latitude": 181, "longitude": 471}
    assert set(ds.data_vars) == {"t2m", "tp", "swvl1"}
    counts = {name: int(ds[name].count().item()) for name in ds.data_vars}
    assert all(value == 37738 for value in counts.values())
    assert str(ds.valid_time.values[0]).startswith("2024-01-01")
    sizes = dict(ds.sizes)
print(f"ERA5-Land OK sizes={sizes} vars={sorted(era['variables'])} nonnull={counts} bytes={era_path.stat().st_size} sha256={era['sha256']}")
