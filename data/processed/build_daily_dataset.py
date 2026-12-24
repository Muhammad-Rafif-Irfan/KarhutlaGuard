#!/usr/bin/env python3
"""Build daily national aggregated dataset (grid_id='ALL') for KarhutlaGuard.

Inputs:
- Historical FIRMS VIIRS_NOAA20_SP chunk CSVs (filename includes YYYY-MM-DD_YYYY-MM-DD)
- Monthly ERA5-Land NetCDF files (variables: t2m, tp, swvl1)

Data integrity rules:
- All detections (l, n, h) from VIIRS_NOAA20_SP are kept without cross-sensor deduplication.
- Only dates explicitly covered by a valid fetched FIRMS chunk receive a numeric count;
  uncovered dates remain NaN (missing != zero).
- ERA5-Land missing dates remain NaN.
- Unit conversions: t2m (K -> °C), tp (m -> mm), swvl1 (m³/m³ unchanged).
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

CHUNK_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.csv$")


def aggregate_firms_chunks(
    firms_dir: Path,
    start_date: str,
    end_date: str,
) -> tuple[pd.Series, list[str], int]:
    """Return `(daily_counts_series, chunk_filenames, total_rows)` over `[start_date, end_date]`."""
    full_idx = pd.date_range(start_date, end_date, freq="D")
    counts = pd.Series(np.nan, index=full_idx, dtype=float, name="hotspot_count")
    covered: set[pd.Timestamp] = set()
    used_files: list[str] = []
    total_rows = 0

    for csv_path in sorted(firms_dir.glob("*.csv")):
        if csv_path.stat().st_size == 0:
            continue
        match = CHUNK_DATE_RE.search(csv_path.name)
        if not match:
            continue
        c_start, c_end = match.group(1), match.group(2)
        chunk_idx = pd.date_range(c_start, c_end, freq="D")
        covered.update(ts for ts in chunk_idx if ts in full_idx)
        df = pd.read_csv(csv_path, usecols=lambda c: c in {"acq_date"})
        used_files.append(csv_path.name)
        total_rows += len(df)
        if not df.empty and "acq_date" in df.columns:
            day_counts = pd.to_datetime(df["acq_date"], errors="coerce").dropna().value_counts()
            for ts, val in day_counts.items():
                if ts in full_idx:
                    prev = counts.loc[ts]
                    counts.loc[ts] = float(val) if np.isnan(prev) else prev + float(val)

    # Set covered-but-empty dates to 0; uncovered dates remain NaN!
    for ts in covered:
        if np.isnan(counts.loc[ts]):
            counts.loc[ts] = 0.0

    return counts, used_files, total_rows


def aggregate_era5land_dir(
    era5_dir: Path,
    start_date: str,
    end_date: str,
) -> tuple[pd.DataFrame, list[str]]:
    """Aggregate monthly ERA5-Land NetCDF files to daily spatial means."""
    full_idx = pd.date_range(start_date, end_date, freq="D")
    out = pd.DataFrame(
        index=full_idx,
        columns=["t2m_c", "precipitation_mm", "soil_water_l1"],
        dtype=float,
    )
    nc_files = sorted(era5_dir.glob("*.nc"))
    if not nc_files:
        return out, []

    import xarray as xr

    daily_frames: list[pd.DataFrame] = []
    used_files: list[str] = []
    for nc_path in nc_files:
        if nc_path.stat().st_size == 0:
            continue
        used_files.append(nc_path.name)
        with xr.open_dataset(nc_path) as ds:
            time_coord = "valid_time" if "valid_time" in ds.coords else "time"
            spatial_dims = [d for d in ds[time_coord].dims]
            # Mean over all non-time dimensions (latitude, longitude).
            all_spatial = [d for d in ds.dims if d != time_coord]
            means = ds[["t2m", "tp", "swvl1"]].mean(dim=all_spatial, skipna=True)
            times = pd.to_datetime(means[time_coord].values).normalize()
            frame = pd.DataFrame({
                "date": times,
                "t2m_c": means["t2m"].values - 273.15,
                "precipitation_mm": means["tp"].values * 1000.0,
                "soil_water_l1": means["swvl1"].values,
            })
            _ = spatial_dims
            # Collapse multiple times per day (e.g. 00:00 and 12:00 UTC).
            daily = frame.groupby("date", as_index=True).agg({
                "t2m_c": "mean",
                "precipitation_mm": "mean",
                "soil_water_l1": "mean",
            })
            daily_frames.append(daily)

    if daily_frames:
        merged = pd.concat(daily_frames).groupby(level=0).mean()
        for col in out.columns:
            aligned = merged[col].reindex(full_idx)
            out[col] = aligned

    return out, used_files


def build_daily_panel(
    firms_dir: Path,
    era5_dir: Path,
    start_date: str,
    end_date: str,
    out_csv: Path,
) -> dict[str, Any]:
    """Assemble and validate the daily national CSV and write provenance metadata."""
    counts, firms_files, firms_rows = aggregate_firms_chunks(firms_dir, start_date, end_date)
    weather, era5_files = aggregate_era5land_dir(era5_dir, start_date, end_date)

    panel = pd.DataFrame({
        "grid_id": "ALL",
        "date": counts.index.strftime("%Y-%m-%d"),
        "hotspot_count": counts.to_numpy(dtype=float),
        "t2m_c": weather["t2m_c"].to_numpy(dtype=float),
        "precipitation_mm": weather["precipitation_mm"].to_numpy(dtype=float),
        "soil_water_l1": weather["soil_water_l1"].to_numpy(dtype=float),
    })

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(out_csv, index=False)

    missing_summary = {
        col: int(panel[col].isna().sum())
        for col in ("hotspot_count", "t2m_c", "precipitation_mm", "soil_water_l1")
    }
    meta: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "output_csv": str(out_csv),
        "grid_id": "ALL",
        "date_range": [start_date, end_date],
        "n_days": int(len(panel)),
        "firms_source": "VIIRS_NOAA20_SP",
        "firms_confidence_filter": "none (all l, n, h retained)",
        "firms_deduplication": "none",
        "firms_chunks_used": len(firms_files),
        "firms_total_detections": int(firms_rows),
        "era5_files_used": len(era5_files),
        "missing_days_per_column": missing_summary,
        "complete_rows": int(panel.dropna().shape[0]),
        "units": {
            "hotspot_count": "raw satellite detections per day (Indonesia bbox 95,-12,142,7)",
            "t2m_c": "degC (mean of 00:00 and 12:00 UTC over bbox)",
            "precipitation_mm": "mm (mean of 00:00 and 12:00 UTC cumulative tp * 1000 over bbox)",
            "soil_water_l1": "m3/m3 (mean of 00:00 and 12:00 UTC over bbox)",
        },
        "caveats": [
            "FIRMS hotspot detections are satellite thermal anomalies, not confirmed fires.",
            "Uncovered dates remain NaN and are never filled with zero.",
            "ERA5-Land values are bbox spatial means, not polygon-clipped to Indonesia ADM0.",
        ],
    }
    meta_path = out_csv.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2024-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument(
        "--firms-dir",
        default=str(Path(__file__).resolve().parents[1] / "raw" / "firms_history"),
    )
    parser.add_argument(
        "--era5-dir",
        default=str(Path(__file__).resolve().parents[1] / "raw" / "era5land_history"),
    )
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "daily_national_2024_2025.csv"),
    )
    args = parser.parse_args(argv)
    meta = build_daily_panel(
        firms_dir=Path(args.firms_dir),
        era5_dir=Path(args.era5_dir),
        start_date=args.start,
        end_date=args.end,
        out_csv=Path(args.out),
    )
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
