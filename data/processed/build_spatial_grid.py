#!/usr/bin/env python3
"""Build a stable national 5 km equal-area grid clipped to Indonesia.

The grid is a modelling/indexing layer, not a claim that every input dataset
has 5 km native resolution. ERA5-Land and other coarser sources must retain
their native-resolution provenance when joined to this target grid.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

import geopandas as gpd
from pyproj import Transformer
from shapely.geometry import box
from shapely.prepared import prep
from shapely.validation import make_valid
from shapely.ops import unary_union

GRID_CRS = "EPSG:6933"  # global equal-area projection; grid units are metres
OUTPUT_CRS = "EPSG:4326"


def grid_indices_for_xy(x: float, y: float, cell_size_m: float) -> tuple[int, int]:
    """Return stable (column, row) indices for a projected coordinate."""
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("x and y must be finite")
    if not math.isfinite(cell_size_m) or cell_size_m <= 0:
        raise ValueError("cell_size_m must be a positive finite number")
    return math.floor(x / cell_size_m), math.floor(y / cell_size_m)


def grid_id_for_indices(col: int, row: int, cell_size_m: float) -> str:
    """Return a stable ID that encodes grid origin indices and cell size."""
    size_km = cell_size_m / 1000
    size_label = str(int(size_km)) if size_km.is_integer() else f"{size_km:g}".replace(".", "p")
    return f"g{size_label}k_{col}_{row}"


def _load_projected_boundary(boundary_path: Path):
    boundary = gpd.read_file(boundary_path)
    if boundary.empty:
        raise ValueError(f"No features found in boundary file: {boundary_path}")
    if boundary.crs is None:
        raise ValueError("Boundary file has no CRS; refusing to assume coordinates")
    projected = boundary.to_crs(GRID_CRS)
    geometries = [make_valid(geom) for geom in projected.geometry if geom is not None and not geom.is_empty]
    if not geometries:
        raise ValueError("Boundary file contains no usable geometries")
    merged = make_valid(unary_union(geometries))
    if merged.is_empty or merged.area <= 0:
        raise ValueError("Dissolved Indonesia boundary is empty or has zero area")
    return merged


def build_grid(
    boundary_path: Path,
    cell_size_m: float = 5000,
    min_land_fraction: float = 0.0,
) -> gpd.GeoDataFrame:
    """Create clipped grid cells in EPSG:6933 with stable IDs and land fractions."""
    if cell_size_m <= 0:
        raise ValueError("cell_size_m must be > 0")
    if not 0 <= min_land_fraction < 1:
        raise ValueError("min_land_fraction must be in [0, 1)")

    land = _load_projected_boundary(boundary_path)
    prepared_land = prep(land)
    minx, miny, maxx, maxy = land.bounds
    min_col, min_row = grid_indices_for_xy(minx, miny, cell_size_m)
    max_col, max_row = grid_indices_for_xy(maxx, maxy, cell_size_m)
    full_cell_area = cell_size_m * cell_size_m

    rows: list[dict[str, Any]] = []
    for col in range(min_col, max_col + 1):
        x0 = col * cell_size_m
        x1 = x0 + cell_size_m
        for row in range(min_row, max_row + 1):
            y0 = row * cell_size_m
            y1 = y0 + cell_size_m
            full_cell = box(x0, y0, x1, y1)
            if not prepared_land.intersects(full_cell):
                continue
            clipped = full_cell.intersection(land)
            if clipped.is_empty:
                continue
            land_fraction = clipped.area / full_cell_area
            if land_fraction <= 0 or land_fraction < min_land_fraction:
                continue
            centroid = clipped.centroid
            rows.append({
                "grid_id": grid_id_for_indices(col, row, cell_size_m),
                "grid_col": col,
                "grid_row": row,
                "cell_size_m": float(cell_size_m),
                "cell_area_km2": clipped.area / 1_000_000,
                "land_fraction": land_fraction,
                "centroid_x_m": centroid.x,
                "centroid_y_m": centroid.y,
                "geometry": clipped,
            })

    if not rows:
        raise ValueError("No grid cells intersected the supplied boundary")
    grid = gpd.GeoDataFrame(rows, geometry="geometry", crs=GRID_CRS)
    transformer = Transformer.from_crs(GRID_CRS, OUTPUT_CRS, always_xy=True)
    lon, lat = transformer.transform(grid["centroid_x_m"].to_numpy(), grid["centroid_y_m"].to_numpy())
    grid["centroid_lon"] = lon
    grid["centroid_lat"] = lat
    return grid.to_crs(OUTPUT_CRS)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--boundary",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "geographic" / "indonesia_admin0.geojson",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "indonesia_grid_5km.gpkg",
    )
    parser.add_argument("--cell-size-m", type=float, default=5000)
    parser.add_argument(
        "--min-land-fraction",
        type=float,
        default=0.0,
        help="Optional minimum fraction of each square cell covered by land (default: retain every intersecting cell).",
    )
    args = parser.parse_args(argv)

    grid = build_grid(args.boundary, args.cell_size_m, args.min_land_fraction)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    grid.to_file(args.out, layer="grid", driver="GPKG", index=False)
    print({
        "output": str(args.out),
        "crs": OUTPUT_CRS,
        "measurement_crs": GRID_CRS,
        "cell_size_m": args.cell_size_m,
        "cells": len(grid),
        "min_land_fraction": args.min_land_fraction,
        "total_clipped_land_area_km2": round(float(grid["cell_area_km2"].sum()), 2),
        "note": "Target grid resolution does not increase the native resolution of source datasets.",
    })


if __name__ == "__main__":
    main()
