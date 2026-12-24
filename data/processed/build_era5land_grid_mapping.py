#!/usr/bin/env python3
"""Build a provenance-preserving lookup from target grid cells to ERA5-Land cells.

This creates an index only. It does not interpolate ERA5-Land values or imply
that the meteorological source has the target grid's finer resolution.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr
from scipy.spatial import cKDTree

EARTH_RADIUS_KM = 6371.0088
DEFAULT_VARIABLES = ("t2m", "tp", "swvl1")


def _unit_sphere(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    lon_r = np.deg2rad(np.asarray(lon, dtype=float).ravel())
    lat_r = np.deg2rad(np.asarray(lat, dtype=float).ravel())
    cos_lat = np.cos(lat_r)
    return np.column_stack((cos_lat * np.cos(lon_r), cos_lat * np.sin(lon_r), np.sin(lat_r)))


def nearest_source_cells(
    target_lon: np.ndarray,
    target_lat: np.ndarray,
    source_lon: np.ndarray,
    source_lat: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return flattened source indices and great-circle distances in km."""
    target_lon = np.asarray(target_lon, dtype=float).ravel()
    target_lat = np.asarray(target_lat, dtype=float).ravel()
    source_lon = np.asarray(source_lon, dtype=float).ravel()
    source_lat = np.asarray(source_lat, dtype=float).ravel()
    if target_lon.size != target_lat.size or target_lon.size == 0:
        raise ValueError("Target longitude/latitude arrays must be non-empty and equal-sized")
    if source_lon.size != source_lat.size or source_lon.size == 0:
        raise ValueError("Source longitude/latitude arrays must be non-empty and equal-sized")
    if not np.isfinite(target_lon).all() or not np.isfinite(target_lat).all():
        raise ValueError("Target coordinates contain non-finite values")
    valid = np.isfinite(source_lon) & np.isfinite(source_lat)
    if not valid.any():
        raise ValueError("Source coordinates contain no finite cells")
    valid_indices = np.flatnonzero(valid)
    tree = cKDTree(_unit_sphere(source_lon[valid], source_lat[valid]))
    chord, local_idx = tree.query(_unit_sphere(target_lon, target_lat), k=1)
    source_indices = valid_indices[local_idx]
    arc = 2.0 * np.arcsin(np.clip(chord / 2.0, 0.0, 1.0))
    return source_indices.astype(np.int64), arc * EARTH_RADIUS_KM


def _coordinate(ds: xr.Dataset, names: tuple[str, ...]) -> tuple[str, xr.DataArray]:
    for name in names:
        if name in ds.coords:
            return name, ds.coords[name]
        if name in ds.variables and name not in ds.data_vars:
            return name, ds[name]
    raise ValueError(f"Could not find any coordinate from {names}")


def build_mapping(
    grid_path: Path,
    source_path: Path,
    variables: tuple[str, ...] = DEFAULT_VARIABLES,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    grid = gpd.read_file(grid_path)
    if grid.empty or "grid_id" not in grid.columns:
        raise ValueError("Target grid must be non-empty and contain grid_id")
    if grid.crs is None:
        raise ValueError("Target grid has no CRS")
    if not grid["grid_id"].is_unique:
        raise ValueError("Target grid_id values must be unique")
    if "centroid_lon" in grid and "centroid_lat" in grid:
        target_lon = grid["centroid_lon"].to_numpy(dtype=float)
        target_lat = grid["centroid_lat"].to_numpy(dtype=float)
    else:
        centroids = grid.to_crs("EPSG:6933").geometry.centroid.to_crs("EPSG:4326")
        target_lon, target_lat = centroids.x.to_numpy(), centroids.y.to_numpy()

    with xr.open_dataset(source_path) as ds:
        missing = [name for name in variables if name not in ds.data_vars]
        if missing:
            raise ValueError(f"Source file is missing requested data variables: {missing}")
        lat_name, lat_da = _coordinate(ds, ("latitude", "lat"))
        lon_name, lon_da = _coordinate(ds, ("longitude", "lon"))
        if lat_da.dims != lon_da.dims:
            if len(lat_da.dims) != 1 or len(lon_da.dims) != 1:
                raise ValueError("Unsupported source coordinate layout")
            source_lon_2d, source_lat_2d = np.meshgrid(lon_da.values, lat_da.values)
            source_dims = (lat_da.dims[0], lon_da.dims[0])
            source_shape = source_lat_2d.shape
        else:
            source_lat_2d = np.asarray(lat_da.values)
            source_lon_2d = np.asarray(lon_da.values)
            source_dims = lat_da.dims
            source_shape = source_lat_2d.shape
        if source_lat_2d.ndim != 2 or source_lon_2d.shape != source_lat_2d.shape:
            raise ValueError("Expected a rectilinear 1-D or curvilinear 2-D latitude/longitude grid")
        flat_idx, distance_km = nearest_source_cells(
            target_lon, target_lat, source_lon_2d, source_lat_2d
        )
        source_rows, source_cols = np.unravel_index(flat_idx, source_shape)
        result = pd.DataFrame({
            "grid_id": grid["grid_id"].astype(str).to_numpy(),
            "target_centroid_lon": target_lon,
            "target_centroid_lat": target_lat,
            "source_lat_index": source_rows.astype(int),
            "source_lon_index": source_cols.astype(int),
            "era5land_lat": source_lat_2d.ravel()[flat_idx],
            "era5land_lon": source_lon_2d.ravel()[flat_idx],
            "nearest_source_distance_km": distance_km,
            "source_lat_dimension": source_dims[0],
            "source_lon_dimension": source_dims[-1],
        })
        meta = {
            "source_product": "ERA5-Land",
            "source_file_used_for_grid_definition": source_path.name,
            "source_coordinate_names": {"latitude": lat_name, "longitude": lon_name},
            "source_coordinate_dimensions": list(source_dims),
            "source_coordinate_shape": list(source_shape),
            "source_variables_verified": list(variables),
            "mapping_method": "nearest native grid-cell centre using spherical 3-D KD-tree",
            "distance_metric": "great-circle distance (Earth mean radius 6371.0088 km)",
            "target_grid_crs": str(grid.crs),
            "source_resolution_note": "Mapping is an index lookup; no downscaling or interpolation is performed.",
            "temporal_note": "This lookup is time-invariant and does not aggregate timestamps or transform accumulated precipitation.",
            "target_cell_count": int(len(result)),
            "max_nearest_source_distance_km": float(distance_km.max()),
            "mean_nearest_source_distance_km": float(distance_km.mean()),
        }
    return result, meta


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=Path(__file__).resolve().parent / "indonesia_grid_5km.gpkg")
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1] / "raw/era5land_history/era5land_2024-01.nc")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "era5land_to_grid_5km.csv")
    parser.add_argument("--variables", nargs="+", default=list(DEFAULT_VARIABLES))
    args = parser.parse_args()

    mapping, metadata = build_mapping(args.grid, args.source, tuple(args.variables))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    mapping.to_csv(args.out, index=False)
    metadata["output_csv"] = args.out.name
    args.out.with_suffix(args.out.suffix + ".meta.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
