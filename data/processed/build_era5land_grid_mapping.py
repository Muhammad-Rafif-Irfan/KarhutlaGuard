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
    source_valid_mask: np.ndarray | None = None,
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
    if source_valid_mask is not None:
        mask = np.asarray(source_valid_mask, dtype=bool).ravel()
        if mask.size != source_lon.size:
            raise ValueError("Source valid-data mask must match the flattened source grid")
        valid &= mask
    if not valid.any():
        raise ValueError("Source grid contains no cells with finite coordinates and valid data")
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
    mask_time_index: int = 0,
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
        # Build a common land-data mask at one representative timestamp. ERA5-Land
        # coordinates also cover ocean cells; those cells must not be selected as
        # nearest neighbours merely because their coordinates are finite.
        source_valid_mask = np.ones(source_shape, dtype=bool)
        mask_variables = []
        for name in variables:
            da = ds[name]
            indexers = {dim: mask_time_index for dim in da.dims if dim not in source_dims}
            if any(index < 0 or index >= da.sizes[dim] for dim, index in indexers.items()):
                raise ValueError(f"mask_time_index {mask_time_index} is out of range for {name}")
            sample = da.isel(indexers) if indexers else da
            if set(sample.dims) != set(source_dims):
                raise ValueError(
                    f"Variable {name} does not resolve to source grid dimensions {source_dims}: {sample.dims}"
                )
            sample_values = np.asarray(sample.transpose(*source_dims).values)
            if sample_values.shape != source_shape:
                raise ValueError(f"Variable {name} does not match source coordinate shape")
            source_valid_mask &= np.isfinite(sample_values)
            mask_variables.append(name)
        flat_idx, distance_km = nearest_source_cells(
            target_lon, target_lat, source_lon_2d, source_lat_2d,
            source_valid_mask=source_valid_mask,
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
            "mapping_method": "nearest native grid-cell centre with common valid-data mask using spherical 3-D KD-tree",
            "valid_data_mask": {
                "policy": "source cell must have finite values for every requested variable at the representative time index",
                "time_index": int(mask_time_index),
                "variables": mask_variables,
                "valid_source_cell_count": int(source_valid_mask.sum()),
                "total_source_cell_count": int(source_valid_mask.size),
            },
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
    parser.add_argument("--mask-time-index", type=int, default=0,
                        help="Time index used to derive the common valid-data mask (default: 0)")
    args = parser.parse_args()

    mapping, metadata = build_mapping(
        args.grid, args.source, tuple(args.variables), args.mask_time_index
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    mapping.to_csv(args.out, index=False)
    metadata["output_csv"] = args.out.name
    args.out.with_suffix(args.out.suffix + ".meta.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
