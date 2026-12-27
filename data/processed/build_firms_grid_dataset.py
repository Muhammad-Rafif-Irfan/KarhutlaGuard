#!/usr/bin/env python3
"""Aggregate FIRMS VIIRS NOAA-20 SP detections into the Indonesia 5 km grid.

Output is sparse: only grid/date pairs with detections are written. The metadata
sidecar records covered dates. An omitted pair is zero only on covered dates;
uncovered dates remain missing.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely import intersects_xy
from shapely.ops import unary_union
from shapely.validation import make_valid

from data.processed.build_spatial_grid import GRID_CRS, grid_id_for_indices

CHUNK_RE = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.csv$")


def load_land_geometry(boundary_path: Path):
    boundary = gpd.read_file(boundary_path)
    if boundary.empty or boundary.crs is None:
        raise ValueError("Boundary must contain features and declare its CRS")
    geometries = [
        make_valid(g) for g in boundary.to_crs(GRID_CRS).geometry
        if g is not None and not g.is_empty
    ]
    if not geometries:
        raise ValueError("Boundary contains no usable geometries")
    land = make_valid(unary_union(geometries))
    if land.is_empty or land.area <= 0:
        raise ValueError("Boundary geometry is empty or has zero area")
    return land


def assign_firms_points(detections: pd.DataFrame, land_geometry, transformer: Transformer,
                        cell_size_m: float = 5000):
    if not np.isfinite(cell_size_m) or cell_size_m <= 0:
        raise ValueError("cell_size_m must be a positive finite number")
    required = {"latitude", "longitude", "acq_date"}
    missing = required.difference(detections.columns)
    if missing:
        raise ValueError(f"FIRMS CSV missing columns: {sorted(missing)}")
    work = detections.loc[:, ["latitude", "longitude", "acq_date"]].copy()
    work["latitude"] = pd.to_numeric(work["latitude"], errors="coerce")
    work["longitude"] = pd.to_numeric(work["longitude"], errors="coerce")
    work["date"] = pd.to_datetime(work["acq_date"], errors="coerce").dt.normalize()
    valid = (
        work["latitude"].between(-90, 90) & work["longitude"].between(-180, 180)
        & work["date"].notna()
    )
    work = work.loc[valid].copy()
    valid_rows = len(work)
    if work.empty:
        return pd.DataFrame(columns=["grid_id", "date", "hotspot_count"]), {
            "input_rows": len(detections), "valid_rows": 0,
            "inside_boundary_rows": 0, "assigned_detections": 0,
        }
    x, y = transformer.transform(work["longitude"].to_numpy(), work["latitude"].to_numpy())
    inside = intersects_xy(land_geometry, np.asarray(x), np.asarray(y))
    work = work.loc[inside].copy()
    x, y = np.asarray(x)[inside], np.asarray(y)[inside]
    cols = np.floor(x / cell_size_m).astype("int64")
    rows = np.floor(y / cell_size_m).astype("int64")
    work["grid_id"] = [
        grid_id_for_indices(int(c), int(r), cell_size_m) for c, r in zip(cols, rows)
    ]
    counts = (
        work.groupby(["grid_id", "date"], as_index=False, observed=True)
        .size().rename(columns={"size": "hotspot_count"})
    )
    counts["hotspot_count"] = counts["hotspot_count"].astype("int64")
    return counts, {
        "input_rows": len(detections), "valid_rows": valid_rows,
        "inside_boundary_rows": int(inside.sum()),
        "assigned_detections": int(counts["hotspot_count"].sum()),
    }


def build_firms_grid_dataset(firms_dir: Path, boundary_path: Path, start_date: str,
                             end_date: str, out_csv: Path, cell_size_m: float = 5000):
    if not np.isfinite(cell_size_m) or cell_size_m <= 0:
        raise ValueError("cell_size_m must be a positive finite number")
    start, end = pd.Timestamp(start_date).normalize(), pd.Timestamp(end_date).normalize()
    if start > end:
        raise ValueError("start_date must be <= end_date")
    full_dates = pd.date_range(start, end, freq="D")
    land = load_land_geometry(boundary_path)
    transformer = Transformer.from_crs("EPSG:4326", GRID_CRS, always_xy=True)
    covered, used_files, parts = set(), [], []
    totals = {"input_rows": 0, "valid_rows": 0, "inside_boundary_rows": 0,
              "assigned_detections": 0}

    for path in sorted(firms_dir.glob("*.csv")):
        if path.stat().st_size == 0:
            continue
        match = CHUNK_RE.search(path.name)
        if not match:
            continue
        chunk_start, chunk_end = map(pd.Timestamp, match.groups())
        if chunk_start > chunk_end:
            raise ValueError(f"Invalid chunk date range: {path.name}")
        chunk_dates = pd.date_range(chunk_start, chunk_end, freq="D")
        in_range = [d for d in chunk_dates if d in full_dates]
        if not in_range:
            continue
        frame = pd.read_csv(path, usecols=lambda c: c in {"latitude", "longitude", "acq_date"})
        if not {"latitude", "longitude", "acq_date"}.issubset(frame.columns):
            raise ValueError(f"FIRMS schema mismatch: {path.name}")
        frame["acq_date"] = pd.to_datetime(frame["acq_date"], errors="coerce").dt.normalize()
        frame = frame[frame["acq_date"].isin(in_range)]
        counts, stats = assign_firms_points(frame, land, transformer, cell_size_m)
        for key in totals:
            totals[key] += stats[key]
        if not counts.empty:
            parts.append(counts)
        covered.update(in_range)
        used_files.append(path.name)

    if parts:
        output = pd.concat(parts, ignore_index=True).groupby(
            ["grid_id", "date"], as_index=False, observed=True
        )["hotspot_count"].sum().sort_values(["date", "grid_id"])
        output["date"] = output["date"].dt.strftime("%Y-%m-%d")
    else:
        output = pd.DataFrame(columns=["grid_id", "date", "hotspot_count"])
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(out_csv, index=False)

    ranges = []
    for day in sorted(covered):
        if not ranges or day != pd.Timestamp(ranges[-1][1]) + pd.Timedelta(days=1):
            ranges.append([day.strftime("%Y-%m-%d"), day.strftime("%Y-%m-%d")])
        else:
            ranges[-1][1] = day.strftime("%Y-%m-%d")
    meta = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "NASA FIRMS VIIRS NOAA-20 (standard processing preferred; near-real-time fallback)",
        "source_products": sorted({
            "VIIRS_NOAA20_SP" if "_sp_" in name else "VIIRS_NOAA20_NRT"
            for name in used_files
        }),
        "date_range_requested": [start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")],
        "grid": {"cell_size_m": cell_size_m, "measurement_crs": GRID_CRS,
                 "grid_id_scheme": "g{resolution_km}k_{projected_col}_{projected_row}",
                 "boundary_path": str(boundary_path)},
        "representation": "sparse positive counts; omitted pairs are zero only on covered dates",
        "covered_day_count": len(covered), "uncovered_day_count": len(full_dates) - len(covered),
        "covered_date_ranges": ranges, "chunks_used": len(used_files),
        "chunk_files": used_files, **totals, "output_rows": len(output),
        "caveats": [
            "FIRMS thermal anomalies are not confirmed fires.",
            "All confidence classes are retained; no cross-sensor deduplication is performed.",
            "Detections outside the Indonesia ADM0 reference geometry are excluded.",
            "Uncovered dates are missing, not zero.",
            "A 5 km target grid does not imply 5 km native sensor resolution."
        ],
    }
    out_csv.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[1]
    parser.add_argument("--start", default="2024-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--firms-dir", type=Path, default=root / "raw" / "firms_history")
    parser.add_argument("--boundary", type=Path, default=root / "geographic" / "indonesia_admin0.geojson")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "firms_grid_5km_2024_2025.csv")
    parser.add_argument("--cell-size-m", type=float, default=5000)
    args = parser.parse_args()
    print(json.dumps(build_firms_grid_dataset(
        args.firms_dir, args.boundary, args.start, args.end, args.out, args.cell_size_m
    ), indent=2))


if __name__ == "__main__":
    main()
