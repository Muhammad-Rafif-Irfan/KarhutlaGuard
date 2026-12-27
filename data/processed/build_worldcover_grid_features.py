#!/usr/bin/env python3
"""Aggregate ESA WorldCover categorical tiles to area-weighted 5 km grid features.

The default 100 m sampling interval is an explicit approximation to the native
10 m map. It avoids pretending that a 100 m sample is a full-resolution scan.
All fractions are based on valid sampled pixels inside each clipped grid cell.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.errors import WindowError
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from shapely.geometry import mapping, box
from shapely.strtree import STRtree

CLASS_NAMES = {
    10: "tree_cover", 20: "shrubland", 30: "grassland",
    40: "cropland", 50: "built_up", 60: "bare_sparse_vegetation",
    70: "snow_ice", 80: "permanent_water", 90: "herbaceous_wetland",
    95: "mangroves", 100: "moss_lichen",
}
VALID_CLASSES = set(CLASS_NAMES)
TILE_RE = re.compile(r"ESA_WorldCover_10m_2021_v200_([NS])(\d{2})([EW])(\d{3})_Map\.tif$")


def tile_bounds_from_name(path: Path):
    match = TILE_RE.fullmatch(path.name)
    if not match:
        raise ValueError(f"Unexpected WorldCover tile filename: {path.name}")
    lat = int(match.group(2)) * (1 if match.group(1) == "N" else -1)
    lon = int(match.group(4)) * (1 if match.group(3) == "E" else -1)
    return box(lon, lat, lon + 3, lat + 3)


def aggregate_sample(values: np.ndarray, inside: np.ndarray, latitudes: np.ndarray,
                     grid_area_km2: float) -> dict:
    """Return cosine-latitude-weighted class areas/fractions for sampled pixels."""
    selected = inside & np.isin(values, list(VALID_CLASSES))
    n_inside = int(inside.sum())
    n_valid = int(selected.sum())
    result = {
        "sample_pixel_count": n_inside,
        "valid_pixel_count": n_valid,
        "valid_coverage_fraction": float(n_valid / n_inside) if n_inside else np.nan,
        "valid_area_km2": np.nan,
        "grid_area_km2": float(grid_area_km2),
    }
    for code, name in CLASS_NAMES.items():
        result[f"wc_{name}_fraction"] = np.nan
        result[f"wc_{name}_area_km2"] = np.nan
    if n_valid == 0:
        return result
    # Geographic source pixels have constant angular dimensions; cos(latitude)
    # approximates their ground-area variation across the Indonesian domain.
    weights = np.cos(np.deg2rad(latitudes[selected])).astype(np.float64)
    total_weight = float(weights.sum())
    result["valid_area_km2"] = float(grid_area_km2 * n_valid / n_inside) if n_inside else np.nan
    for code, name in CLASS_NAMES.items():
        class_weight = float(weights[values[selected] == code].sum())
        result[f"wc_{name}_fraction"] = class_weight / total_weight
        result[f"wc_{name}_area_km2"] = result["valid_area_km2"] * class_weight / total_weight
    return result


def build(grid_path: Path, tile_dir: Path, out_path: Path,
          sample_factor: int = 10, all_touched: bool = False) -> dict:
    if sample_factor < 1:
        raise ValueError("sample_factor must be >= 1")
    grid = gpd.read_file(grid_path)
    if grid.crs is None:
        raise ValueError("Grid has no CRS")
    if "grid_id" not in grid or grid["grid_id"].duplicated().any():
        raise ValueError("Grid must contain unique grid_id values")
    grid_ll = grid.to_crs("EPSG:4326").reset_index(drop=True)
    tile_paths = sorted(tile_dir.glob("*.tif"))
    if not tile_paths:
        raise FileNotFoundError(f"No WorldCover GeoTIFF tiles in {tile_dir}")
    tile_geoms = [tile_bounds_from_name(p) for p in tile_paths]
    tree = STRtree(np.asarray(tile_geoms, dtype=object))
    rows = []
    for i, cell in grid_ll.iterrows():
        geom = cell.geometry
        if geom is None or geom.is_empty:
            continue
        candidates = tree.query(geom, predicate="intersects")
        class_weights = {code: 0.0 for code in CLASS_NAMES}
        total_inside = 0
        total_valid = 0
        weighted_valid = 0.0
        weighted_inside = 0.0
        for tile_idx in candidates:
            path = tile_paths[int(tile_idx)]
            with rasterio.open(path) as src:
                if src.crs is None or src.count < 1:
                    raise ValueError(f"Missing raster CRS/band: {path}")
                if src.crs.to_epsg() != 4326:
                    raise ValueError(f"Expected EPSG:4326 WorldCover tile: {path}")
                bounds = geom.bounds
                window = from_bounds(*bounds, transform=src.transform)
                window = window.round_offsets().round_lengths()
                try:
                    window = window.intersection(
                        rasterio.windows.Window(0, 0, src.width, src.height)
                    )
                except WindowError:
                    # STRtree's intersects predicate also returns tiles that only
                    # touch a grid cell at the nominal tile edge. Such a tile can
                    # have no raster pixels inside the cell; skip it safely.
                    continue
                if window.width <= 0 or window.height <= 0:
                    continue
                out_h = max(1, math.ceil(window.height / sample_factor))
                out_w = max(1, math.ceil(window.width / sample_factor))
                data = src.read(1, window=window, out_shape=(out_h, out_w), resampling=rasterio.enums.Resampling.nearest)
                transform = src.window_transform(window) * rasterio.Affine.scale(
                    window.width / out_w, window.height / out_h
                )
                inside = geometry_mask(
                    [mapping(geom)], out_shape=data.shape, transform=transform,
                    invert=True, all_touched=all_touched,
                )
                n_in = int(inside.sum())
                if n_in == 0:
                    continue
                lat_rows = transform.f + (np.arange(out_h) + 0.5) * transform.e
                latitudes = np.broadcast_to(lat_rows[:, None], data.shape)
                valid = inside & np.isin(data, list(VALID_CLASSES))
                total_inside += n_in
                total_valid += int(valid.sum())
                weighted_inside += float(np.cos(np.deg2rad(latitudes[inside])).sum())
                if valid.any():
                    weights = np.cos(np.deg2rad(latitudes[valid]))
                    weighted_valid += float(weights.sum())
                    for code in CLASS_NAMES:
                        class_weights[code] += float(weights[data[valid] == code].sum())
        grid_area = float(cell.get("cell_area_km2", np.nan))
        record = {
            "grid_id": str(cell["grid_id"]),
            "sample_pixel_count": total_inside,
            "valid_pixel_count": total_valid,
            "valid_coverage_fraction": total_valid / total_inside if total_inside else np.nan,
            "valid_area_km2_approx": grid_area * total_valid / total_inside if total_inside else np.nan,
            "grid_area_km2": grid_area,
        }
        for code, name in CLASS_NAMES.items():
            fraction = class_weights[code] / weighted_valid if weighted_valid > 0 else np.nan
            record[f"wc_{name}_fraction"] = fraction
            record[f"wc_{name}_area_km2_approx"] = (
                record["valid_area_km2_approx"] * fraction if np.isfinite(fraction) else np.nan
            )
        rows.append(record)
    features = pd.DataFrame(rows)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(out_path, index=False, compression="zstd")
    meta = {
        "source_product": "ESA WorldCover 2021 v200 Map",
        "source_tiles_directory": str(tile_dir),
        "tile_count": len(tile_paths),
        "target_grid": str(grid_path),
        "output": str(out_path),
        "source_class_codes": CLASS_NAMES,
        "source_resolution_m": 10,
        "sampling_factor": sample_factor,
        "approximate_sampling_interval_m": 10 * sample_factor,
        "sampling_method": "nearest-neighbour decimation of source raster windows; cosine(latitude)-weighted class proportions",
        "area_note": "Area km2 columns are approximate, scaled to clipped grid cell area using valid sampled-pixel coverage. Fractions use valid sampled pixels only.",
        "all_touched": all_touched,
        "grid_cells": int(len(grid)),
        "grid_cells_with_sampled_coverage": int((features.sample_pixel_count > 0).sum()),
        "grid_cells_with_valid_class_pixels": int((features.valid_pixel_count > 0).sum()),
        "total_sampled_pixels_inside_grid": int(features.sample_pixel_count.sum()),
        "total_valid_sampled_pixels": int(features.valid_pixel_count.sum()),
        "limitations": [
            "WorldCover is a 2021 categorical land-cover map, not a time-varying predictor.",
            "Default 100 m sampling is an approximation, not an exact 10 m pixel-area overlay.",
            "Cosine-latitude weighting approximates ground pixel area for the geographic raster.",
            "NoData and class 0 are excluded from class fractions and represented through valid_coverage_fraction.",
            "Grid cells without valid samples remain present with missing class fractions.",
        ],
    }
    out_path.with_suffix(out_path.suffix + ".meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=root / "processed/indonesia_grid_5km.gpkg")
    parser.add_argument("--tiles", type=Path, default=root / "raw/worldcover_2021_v200_tiles")
    parser.add_argument("--out", type=Path, default=root / "processed/worldcover_grid_5km.parquet")
    parser.add_argument("--sample-factor", type=int, default=10,
                        help="Read one nearest-neighbour sample per N x N source pixels; 10 approximates 100 m.")
    parser.add_argument("--all-touched", action="store_true",
                        help="Include sampled pixels touched by cell boundary instead of centre-based inclusion.")
    args = parser.parse_args()
    print(json.dumps(build(args.grid, args.tiles, args.out, args.sample_factor, args.all_touched), indent=2))


if __name__ == "__main__":
    main()
