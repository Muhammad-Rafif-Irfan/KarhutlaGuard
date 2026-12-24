#!/usr/bin/env python3
"""Fetch a single ERA5-Land one-day probe for the Indonesia bounding box.

CDS_API_KEY is read from the environment and placed only in a mode-0600
configuration in a private temporary HOME, removed in finally. This script does
not fetch a year or loop over dates.
"""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

key = os.environ.get("CDS_API_KEY")
if not key:
    raise SystemExit("CDS_API_KEY is required in the environment")

import cdsapi

out = Path(__file__).resolve().parents[1] / "raw/era5land_probe_2024-01-01.nc"
out.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix="kg-cds-") as home:
    os.chmod(home, 0o700)
    config = Path(home) / ".cdsapirc"
    config.write_text("url: https://cds.climate.copernicus.eu/api" + chr(10) + "key: " + key + chr(10))
    os.chmod(config, 0o600)
    previous_home = os.environ.get("HOME")
    os.environ["HOME"] = home
    try:
        client = cdsapi.Client(quiet=True, verify=True)
        request = {
            "variable": [
                "2m_temperature",
                "total_precipitation",
                "volumetric_soil_water_layer_1",
            ],
            "year": ["2024"],
            "month": ["01"],
            "day": ["01"],
            "time": ["00:00", "12:00"],
            "data_format": "netcdf",
            "download_format": "unarchived",
            "area": [6, 95, -12, 142],
        }
        client.retrieve("reanalysis-era5-land", request, str(out))
    finally:
        if previous_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = previous_home
print(f"saved={out.relative_to(out.parents[1])} bytes={out.stat().st_size}")
