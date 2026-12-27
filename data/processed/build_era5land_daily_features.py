#!/usr/bin/env python3
"""Create daily grid-cell ERA5-Land features from the 00/12 UTC archive.

ERA5-Land total_precipitation at 00 UTC is the 24-hour accumulation ending
at that timestamp, so it is assigned to the previous UTC calendar day.
Temperature and soil-water values are retained as separate 00/12 UTC snapshots;
they are not described as full-day means.
"""
from __future__ import annotations

import argparse
import calendar
import json
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import xarray as xr

VARIABLES = ("t2m", "tp", "swvl1")


def precipitation_day_for_timestamp(timestamp: str | pd.Timestamp) -> pd.Timestamp:
    """ERA5-Land 00 UTC accumulation belongs to the preceding UTC day."""
    ts = pd.Timestamp(timestamp)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    if ts.hour != 0 or ts.minute != 0 or ts.second != 0:
        raise ValueError("Daily ERA5-Land precipitation must be sampled at 00:00 UTC")
    return ts.normalize() - pd.Timedelta(days=1)


def _normalise_unit(unit: str) -> str:
    return " ".join(str(unit).strip().lower().replace("**", "^").split())


def convert_era5land_values(variable: str, values: np.ndarray, units: str) -> tuple[np.ndarray, str]:
    """Validate expected ERA5-Land native units and convert to model units."""
    arr = np.asarray(values, dtype=np.float64)
    unit = _normalise_unit(units)
    if variable == "t2m":
        if unit in {"k", "kelvin"}:
            return arr - 273.15, "degC"
        if unit in {"°c", "degc", "c"}:
            return arr, "degC"
        raise ValueError(f"Unsupported t2m units: {units!r}")
    if variable == "tp":
        if unit in {"m", "metre", "meter", "m of water equivalent"}:
            return arr * 1000.0, "mm"
        if unit in {"mm", "millimetre", "millimeter"}:
            return arr, "mm"
        raise ValueError(f"Unsupported tp units: {units!r}")
    if variable == "swvl1":
        if unit in {"m^3 m^-3", "m3 m-3", "m^3/m^3", "m3/m3", "1", "dimensionless"}:
            return arr, "m3 m-3"
        raise ValueError(f"Unsupported swvl1 units: {units!r}")
    raise ValueError(f"Unsupported ERA5-Land variable: {variable}")


def _time_coordinate(ds: xr.Dataset) -> str:
    for name in ("valid_time", "time"):
        if name in ds.coords:
            return name
    raise ValueError("NetCDF file has no valid_time/time coordinate")


def _spatial_dimensions(ds: xr.Dataset) -> tuple[str, str]:
    lat = "latitude" if "latitude" in ds.coords else "lat"
    lon = "longitude" if "longitude" in ds.coords else "lon"
    if lat not in ds.coords or lon not in ds.coords:
        raise ValueError("NetCDF file must contain latitude/longitude coordinates")
    if ds[lat].ndim != 1 or ds[lon].ndim != 1:
        raise ValueError("This extractor expects the regular lat/lon grid returned by CDS")
    return ds[lat].dims[0], ds[lon].dims[0]


def _extract_cell_values(
    ds: xr.Dataset,
    variable: str,
    timestamp: pd.Timestamp,
    time_name: str,
    lat_dim: str,
    lon_dim: str,
    lat_idx: np.ndarray,
    lon_idx: np.ndarray,
) -> tuple[np.ndarray, str]:
    if variable not in ds.data_vars:
        raise ValueError(f"Missing data variable {variable!r}")
    da = ds[variable]
    if time_name not in da.dims:
        raise ValueError(f"{variable} has no {time_name!r} dimension")
    selected = da.sel({time_name: np.datetime64(timestamp.to_datetime64())})
    values = selected.transpose(lat_dim, lon_dim).values
    sampled = np.asarray(values[lat_idx, lon_idx], dtype=np.float64)
    units = str(da.attrs.get("units", ""))
    if not units:
        raise ValueError(f"{variable} has no units attribute; refusing implicit conversion")
    return convert_era5land_values(variable, sampled, units)


def _validate_mapping(mapping: pd.DataFrame) -> None:
    required = {
        "grid_id", "source_lat_index", "source_lon_index",
        "era5land_lat", "era5land_lon",
    }
    missing = sorted(required - set(mapping.columns))
    if missing:
        raise ValueError(f"Mapping file is missing columns: {missing}")
    if mapping.empty or mapping["grid_id"].duplicated().any():
        raise ValueError("Mapping must contain unique, non-empty grid_id rows")
    for name in ("source_lat_index", "source_lon_index"):
        if (mapping[name] < 0).any():
            raise ValueError(f"{name} cannot contain negative values")


def _get_timestamp(ds: xr.Dataset, time_name: str, timestamp: pd.Timestamp) -> bool:
    values = pd.to_datetime(ds[time_name].values)
    return bool(np.any(values == timestamp.to_datetime64()))


def build_month(
    source_file: Path,
    next_source_file: Path | None,
    mapping: pd.DataFrame,
    output_file: Path,
) -> dict:
    _validate_mapping(mapping)
    lat_idx = mapping["source_lat_index"].to_numpy(dtype=int)
    lon_idx = mapping["source_lon_index"].to_numpy(dtype=int)
    grid_ids = mapping["grid_id"].astype(str).to_numpy()
    month_start = pd.Timestamp(source_file.stem[-7:] + "-01")
    n_days = calendar.monthrange(month_start.year, month_start.month)[1]

    with xr.open_dataset(source_file) as current:
        time_name = _time_coordinate(current)
        lat_dim, lon_dim = _spatial_dimensions(current)
        for var in VARIABLES:
            if var not in current.data_vars:
                raise ValueError(f"{source_file.name} missing {var}")
        if int(lat_idx.max()) >= current.sizes[lat_dim] or int(lon_idx.max()) >= current.sizes[lon_dim]:
            raise ValueError("Mapping indices exceed ERA5-Land source dimensions")

        next_ds = xr.open_dataset(next_source_file) if next_source_file else None
        rows = []
        missing_precip_dates = []
        unit_map = {}
        try:
            for day in range(1, n_days + 1):
                date = pd.Timestamp(year=month_start.year, month=month_start.month, day=day)
                row = pd.DataFrame({"grid_id": grid_ids, "date": date.date().isoformat()})
                for hour, suffix in ((0, "00"), (12, "12")):
                    stamp = date + pd.Timedelta(hours=hour)
                    for var, out_name in (("t2m", f"t2m_{suffix}_utc_c"), ("swvl1", f"swvl1_{suffix}_utc")):
                        if _get_timestamp(current, time_name, stamp):
                            vals, unit_out = _extract_cell_values(
                                current, var, stamp, time_name, lat_dim, lon_dim, lat_idx, lon_idx
                            )
                            row[out_name] = vals
                            unit_map[out_name] = unit_out
                        else:
                            row[out_name] = np.nan

                tp_stamp = date + pd.Timedelta(days=1)
                tp_ds = current
                if not _get_timestamp(current, time_name, tp_stamp):
                    if next_ds is not None and _get_timestamp(next_ds, _time_coordinate(next_ds), tp_stamp):
                        tp_ds = next_ds
                    else:
                        row["tp_daily_mm"] = np.nan
                        missing_precip_dates.append(date.date().isoformat())
                        rows.append(row)
                        continue
                tp_time_name = _time_coordinate(tp_ds)
                tp_lat_dim, tp_lon_dim = _spatial_dimensions(tp_ds)
                vals, unit_out = _extract_cell_values(
                    tp_ds, "tp", tp_stamp, tp_time_name, tp_lat_dim, tp_lon_dim, lat_idx, lon_idx
                )
                row["tp_daily_mm"] = vals
                unit_map["tp_daily_mm"] = unit_out
                rows.append(row)
        finally:
            if next_ds is not None:
                next_ds.close()

    output = pd.concat(rows, ignore_index=True)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output.to_parquet(output_file, index=False, compression="zstd")
    metadata = {
        "source_product": "ERA5-Land hourly reanalysis",
        "source_file": source_file.name,
        "next_month_source_file": next_source_file.name if next_source_file else None,
        "target_date_month": month_start.strftime("%Y-%m"),
        "target_grid_cells": int(mapping.shape[0]),
        "output_rows": int(len(output)),
        "output_file": output_file.name,
        "format": "Parquet (zstd)",
        "units": unit_map,
        "temporal_semantics": {
            "t2m_00_utc_c": "2m temperature snapshot at 00:00 UTC; converted from K to degC",
            "t2m_12_utc_c": "2m temperature snapshot at 12:00 UTC; converted from K to degC",
            "swvl1_00_utc": "top-layer volumetric soil water snapshot at 00:00 UTC",
            "swvl1_12_utc": "top-layer volumetric soil water snapshot at 12:00 UTC",
            "tp_daily_mm": "24-hour total precipitation ending at next calendar day's 00:00 UTC; assigned to target date; converted from m to mm",
        },
        "missing_precipitation_dates": missing_precip_dates,
        "missing_precipitation_date_count": len(missing_precip_dates),
        "missing_policy": "Missing timestamps remain NaN; no zero imputation.",
        "spatial_policy": "Values are sampled from mapped native ERA5-Land cells; target grid does not imply finer source resolution.",
    }
    output_file.with_suffix(output_file.suffix + ".meta.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    base = Path(__file__).resolve().parent
    parser.add_argument("--mapping", type=Path, default=base / "era5land_to_grid_5km.csv")
    parser.add_argument("--input-dir", type=Path, default=base.parent / "raw" / "era5land_history")
    parser.add_argument("--out-dir", type=Path, default=base / "era5land_grid_daily")
    parser.add_argument("--start-month", default="2024-01", help="Inclusive YYYY-MM")
    parser.add_argument("--end-month", default="2025-12", help="Inclusive YYYY-MM")
    args = parser.parse_args()

    start = pd.Period(args.start_month, freq="M")
    end = pd.Period(args.end_month, freq="M")
    if start > end:
        raise SystemExit("--start-month must be <= --end-month")
    mapping = pd.read_csv(args.mapping, dtype={"grid_id": str})
    files = {p.stem[-7:]: p for p in args.input_dir.glob("era5land_????-??.nc")}
    for period in pd.period_range(start, end, freq="M"):
        key = str(period)
        if key not in files:
            raise SystemExit(f"Missing monthly source file: era5land_{key}.nc")
        next_key = str(period + 1)
        next_file = files.get(next_key)
        out = args.out_dir / f"era5land_grid_daily_{key}.parquet"
        if out.exists():
            print(f"skip existing: {out}")
            continue
        metadata = build_month(files[key], next_file, mapping, out)
        print(json.dumps(metadata, ensure_ascii=False))


if __name__ == "__main__":
    main()
