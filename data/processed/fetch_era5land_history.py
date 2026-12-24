#!/usr/bin/env python3
"""Fetch monthly ERA5-Land NetCDF files for Indonesia bbox (resumable).

CDS_API_KEY is read strictly from the environment and written only to a mode-0600
`.cdsapirc` inside a private temporary HOME that is deleted on exit.
"""
from __future__ import annotations

import argparse
import calendar
import os
import tempfile
from pathlib import Path

DEFAULT_VARIABLES = [
    "2m_temperature",
    "total_precipitation",
    "volumetric_soil_water_layer_1",
]
DEFAULT_TIMES = ["00:00", "12:00"]
DEFAULT_AREA = [6, 95, -12, 142]  # [north, west, south, east]


def iter_year_months(start_year: int, start_month: int, end_year: int, end_month: int) -> list[tuple[int, int]]:
    if (start_year, start_month) > (end_year, end_month):
        raise ValueError("start year/month must be <= end year/month")
    result: list[tuple[int, int]] = []
    y, m = start_year, start_month
    while (y, m) <= (end_year, end_month):
        result.append((y, m))
        if m == 12:
            y, m = y + 1, 1
        else:
            m += 1
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-year", type=int, default=2024)
    parser.add_argument("--start-month", type=int, default=1)
    parser.add_argument("--end-year", type=int, default=2025)
    parser.add_argument("--end-month", type=int, default=12)
    parser.add_argument(
        "--out-dir",
        default=str(Path(__file__).resolve().parents[1] / "raw" / "era5land_history"),
        help="Output directory for monthly NetCDF files.",
    )
    args = parser.parse_args(argv)

    key = os.environ.get("CDS_API_KEY")
    if not key:
        raise SystemExit("CDS_API_KEY is required in the environment")

    import cdsapi

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    months = iter_year_months(args.start_year, args.start_month, args.end_year, args.end_month)

    with tempfile.TemporaryDirectory(prefix="kg-cds-") as home:
        os.chmod(home, 0o700)
        config = Path(home) / ".cdsapirc"
        config.write_text(f"url: https://cds.climate.copernicus.eu/api\nkey: {key}\n", encoding="utf-8")
        os.chmod(config, 0o600)
        previous_home = os.environ.get("HOME")
        os.environ["HOME"] = home
        try:
            client = cdsapi.Client(quiet=True, verify=True)
            skipped = 0
            fetched = 0
            for idx, (year, month) in enumerate(months, start=1):
                out_path = out_dir / f"era5land_{year:04d}-{month:02d}.nc"
                if out_path.exists() and out_path.stat().st_size > 0:
                    skipped += 1
                    continue
                n_days = calendar.monthrange(year, month)[1]
                request = {
                    "variable": DEFAULT_VARIABLES,
                    "year": [f"{year:04d}"],
                    "month": [f"{month:02d}"],
                    "day": [f"{d:02d}" for d in range(1, n_days + 1)],
                    "time": DEFAULT_TIMES,
                    "data_format": "netcdf",
                    "download_format": "unarchived",
                    "area": DEFAULT_AREA,
                }
                print(f"[{idx}/{len(months)}] retrieving {out_path.name} ({n_days} days)...")
                last_err: Exception | None = None
                for attempt in range(1, 4):
                    try:
                        client.retrieve("reanalysis-era5-land", request, str(out_path))
                        last_err = None
                        break
                    except Exception as exc:
                        last_err = exc
                        print(f"    attempt {attempt}/3 failed ({type(exc).__name__}); retrying...")
                if last_err is not None:
                    raise last_err
                fetched += 1
                print(f"    saved={out_path.name} bytes={out_path.stat().st_size}")
            print(f"done: months={len(months)} skipped_existing={skipped} fetched={fetched}")
        finally:
            if previous_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = previous_home


if __name__ == "__main__":
    main()
