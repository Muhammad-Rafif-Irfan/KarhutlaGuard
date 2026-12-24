#!/usr/bin/env python3
"""Assemble daily, grid-indexed model features from spatial preprocessing outputs.

Writes one Parquet file per month. FIRMS absences become zero only on dates
explicitly covered by the FIRMS metadata; uncovered dates remain null.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


def load_firms_coverage(meta_path: Path) -> set[str]:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    covered: set[str] = set()
    for start, end in meta.get("covered_date_ranges", []):
        covered.update(
            d.strftime("%Y-%m-%d")
            for d in pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="D")
        )
    return covered


def read_unique_parquet(path: Path, key: str, label: str) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    if key not in frame or frame[key].isna().any() or frame[key].duplicated().any():
        raise ValueError(f"{label} must contain unique, non-null {key}")
    frame[key] = frame[key].astype(str)
    return frame


def build_daily_panel(
    grid: pd.DataFrame,
    era_day: pd.DataFrame,
    firms: pd.DataFrame,
    covered_dates: set[str],
    date: str,
    peat: pd.DataFrame | None = None,
    worldcover: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build one complete grid-day panel while preserving source missingness."""
    if "grid_id" not in grid or grid.grid_id.isna().any() or grid.grid_id.duplicated().any():
        raise ValueError("Grid must contain unique, non-null grid_id")
    ids = set(grid.grid_id.astype(str))
    if not {"grid_id", "date"}.issubset(era_day.columns):
        raise ValueError("ERA5-Land daily input must contain grid_id and date")
    era_day = era_day.copy()
    era_day["grid_id"] = era_day.grid_id.astype(str)
    era_day["date"] = pd.to_datetime(era_day.date).dt.strftime("%Y-%m-%d")
    era_day = era_day.loc[era_day.date == date]
    if era_day.grid_id.duplicated().any():
        raise ValueError(f"ERA5-Land has duplicate grid_id rows for {date}")
    # ERA5-Land may legitimately be absent for some target cells or dates.
    # Reject foreign IDs, but preserve uncovered cells as null after the left join.
    extra_era_ids = set(era_day.grid_id) - ids
    if extra_era_ids:
        raise ValueError(f"ERA5-Land contains grid IDs outside target grid for {date}")

    panel = grid.copy()
    panel["grid_id"] = panel.grid_id.astype(str)
    panel["date"] = date
    panel = panel.merge(era_day, on=["grid_id", "date"], how="left", validate="one_to_one")

    if not {"grid_id", "date", "hotspot_count"}.issubset(firms.columns):
        raise ValueError("FIRMS input must contain grid_id, date, hotspot_count")
    day_firms = firms.copy()
    day_firms["grid_id"] = day_firms.grid_id.astype(str)
    day_firms["date"] = pd.to_datetime(day_firms.date).dt.strftime("%Y-%m-%d")
    day_firms = day_firms.loc[day_firms.date == date, ["grid_id", "hotspot_count"]]
    if day_firms.grid_id.duplicated().any():
        raise ValueError(f"FIRMS has duplicate grid_id rows for {date}")
    if not set(day_firms.grid_id).issubset(ids):
        raise ValueError(f"FIRMS contains grid IDs outside target grid for {date}")
    day_firms["hotspot_count"] = pd.to_numeric(day_firms.hotspot_count, errors="raise")
    counts = day_firms.hotspot_count.to_numpy(dtype=float)
    if not pd.notna(counts).all() or not (counts >= 0).all() or not (counts % 1 == 0).all():
        raise ValueError("FIRMS hotspot_count must contain finite, nonnegative integer counts")
    panel = panel.merge(day_firms, on="grid_id", how="left", validate="one_to_one")
    panel = panel.rename(columns={"hotspot_count": "firms_hotspot_count"})
    is_covered = date in covered_dates
    panel["firms_covered"] = is_covered
    if is_covered:
        panel["firms_hotspot_count"] = panel.firms_hotspot_count.fillna(0).astype("int64")
    else:
        panel["firms_hotspot_count"] = pd.Series(pd.NA, index=panel.index, dtype="Int64")

    for static, label in ((peat, "peat"), (worldcover, "WorldCover")):
        if static is None:
            continue
        if "grid_id" not in static or static.grid_id.duplicated().any():
            raise ValueError(f"{label} features must have unique grid_id")
        overlap = (set(static.grid_id.astype(str)) - ids)
        if overlap:
            raise ValueError(f"{label} features contain grid IDs outside target grid")
        panel = panel.merge(static, on="grid_id", how="left", validate="one_to_one")
    return panel


def build(
    grid_path: Path,
    firms_path: Path,
    era_dir: Path,
    out_dir: Path,
    start_month: str,
    end_month: str,
    peat_path: Path | None = None,
    worldcover_path: Path | None = None,
) -> dict:
    import geopandas as gpd

    grid_geo = gpd.read_file(grid_path)
    if grid_geo.crs is None:
        raise ValueError("Target grid has no CRS")
    grid = pd.DataFrame(grid_geo.drop(columns="geometry"))
    grid["grid_id"] = grid.grid_id.astype(str)
    if grid.grid_id.duplicated().any():
        raise ValueError("Target grid contains duplicate grid_id")

    firms_path = firms_path.resolve()
    firms = pd.read_csv(firms_path, dtype={"grid_id": str})
    firms["grid_id"] = firms.grid_id.astype(str)
    firms["date"] = pd.to_datetime(firms.date).dt.strftime("%Y-%m-%d")
    if firms.duplicated(["grid_id", "date"]).any():
        raise ValueError("FIRMS input contains duplicate grid_id/date keys")
    firms_by_date = {day: part for day, part in firms.groupby("date", sort=False)}
    coverage_path = firms_path.with_suffix(".meta.json")
    if not coverage_path.exists():
        raise FileNotFoundError(f"FIRMS coverage metadata is required: {coverage_path}")
    covered_dates = load_firms_coverage(coverage_path)

    peat = read_unique_parquet(peat_path, "grid_id", "Peatland") if peat_path else None
    worldcover = read_unique_parquet(worldcover_path, "grid_id", "WorldCover") if worldcover_path else None
    start, end = pd.Period(start_month, "M"), pd.Period(end_month, "M")
    if start > end:
        raise ValueError("start_month must be <= end_month")
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for period in pd.period_range(start, end, freq="M"):
        era_path = era_dir / f"era5land_grid_daily_{period}.parquet"
        if not era_path.exists():
            raise FileNotFoundError(f"Missing ERA5-Land daily features: {era_path}")
        era_month = pd.read_parquet(era_path)
        if not {"grid_id", "date"}.issubset(era_month.columns):
            raise ValueError(f"ERA5-Land file has invalid schema: {era_path}")
        era_month["grid_id"] = era_month.grid_id.astype(str)
        era_month["date"] = pd.to_datetime(era_month.date).dt.strftime("%Y-%m-%d")
        if era_month.duplicated(["grid_id", "date"]).any():
            raise ValueError(f"Duplicate grid_id/date keys in {era_path}")
        era_by_date = {day: part for day, part in era_month.groupby("date", sort=False)}
        out_path = out_dir / f"karhutlaguard_grid_daily_{period}.parquet"
        if out_path.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {out_path}")
        writer = None
        completed = False
        try:
            for date in pd.period_range(period.start_time, period.end_time, freq="D"):
                date_str = date.strftime("%Y-%m-%d")
                era_day = era_by_date.get(date_str, era_month.iloc[0:0])
                day_firms = firms_by_date.get(date_str, firms.iloc[0:0])
                panel = build_daily_panel(
                    grid, era_day, day_firms, covered_dates, date_str, peat, worldcover
                )
                table = pa.Table.from_pandas(panel, preserve_index=False)
                if writer is None:
                    writer = pq.ParquetWriter(out_path, table.schema, compression="zstd")
                writer.write_table(table)
            completed = True
        finally:
            if writer is not None:
                writer.close()
            if not completed and out_path.exists():
                out_path.unlink()
        written.append({"month": str(period), "file": out_path.name})
    manifest = {
        "dataset": "KarhutlaGuard grid-daily feature panel",
        "target_grid": str(grid_path),
        "grid_cells": int(len(grid)),
        "firms_source": str(firms_path),
        "firms_covered_dates": len(covered_dates),
        "era5land_daily_directory": str(era_dir),
        "peat_features_included": peat_path is not None,
        "worldcover_features_included": worldcover_path is not None,
        "date_range": [start.start_time.strftime("%Y-%m-%d"), end.end_time.strftime("%Y-%m-%d")],
        "monthly_outputs": written,
        "semantics": {
            "firms_hotspot_count": "VIIRS thermal-anomaly detections per grid/date; zero only when date is covered by FIRMS metadata; null otherwise; not confirmed fire labels",
            "era5land": "Native source-cell values mapped to target grid; missing timestamps remain null",
            "peatland": "Area-weighted harmonized SimU attributes; missing overlap remains null",
            "worldcover": "Static 2021 land-cover composition; sampled fractions and area estimates retain approximation caveats",
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=base / "indonesia_grid_5km.gpkg")
    parser.add_argument("--firms", type=Path, default=base / "firms_grid_5km_2024_2025.csv")
    parser.add_argument("--era5-dir", type=Path, default=base / "era5land_grid_daily")
    parser.add_argument("--peat", type=Path, default=base / "peat_grid_5km.parquet")
    parser.add_argument("--worldcover", type=Path, default=base / "worldcover_grid_5km.parquet")
    parser.add_argument("--out-dir", type=Path, default=base / "model_dataset")
    parser.add_argument("--start-month", default="2024-01")
    parser.add_argument("--end-month", default="2025-12")
    args = parser.parse_args()
    print(json.dumps(build(
        args.grid, args.firms, args.era5_dir, args.out_dir,
        args.start_month, args.end_month,
        args.peat if args.peat.exists() else None,
        args.worldcover if args.worldcover.exists() else None,
    ), indent=2))


if __name__ == "__main__":
    main()
