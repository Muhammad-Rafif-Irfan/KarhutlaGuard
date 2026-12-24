from __future__ import annotations

import json

import geopandas as gpd
import pandas as pd
from pyproj import Transformer
from shapely.geometry import box

from data.processed.build_firms_grid_dataset import (
    assign_firms_points,
    build_firms_grid_dataset,
    load_land_geometry,
)
from data.processed.build_spatial_grid import GRID_CRS


def test_assign_firms_points_groups_detections_and_excludes_outside(tmp_path):
    boundary = gpd.GeoDataFrame(
        {"name": ["test"]},
        geometry=[box(100.0, -1.0, 100.2, -0.8)],
        crs="EPSG:4326",
    )
    path = tmp_path / "boundary.gpkg"
    boundary.to_file(path, driver="GPKG", index=False)
    land = load_land_geometry(path)
    transformer = Transformer.from_crs("EPSG:4326", GRID_CRS, always_xy=True)
    detections = pd.DataFrame({
        "latitude": [-0.95, -0.94, -0.90, 0.0],
        "longitude": [100.05, 100.05, 100.10, 101.0],
        "acq_date": ["2024-01-01", "2024-01-01", "2024-01-02", "2024-01-01"],
    })

    counts, stats = assign_firms_points(detections, land, transformer)

    assert counts["hotspot_count"].sum() == 3
    assert stats["input_rows"] == 4
    assert stats["inside_boundary_rows"] == 3
    assert counts.groupby("date")["hotspot_count"].sum().to_dict() == {
        pd.Timestamp("2024-01-01"): 2,
        pd.Timestamp("2024-01-02"): 1,
    }


def test_sparse_output_distinguishes_zero_from_uncovered_date(tmp_path):
    firms_dir = tmp_path / "firms"
    firms_dir.mkdir()
    boundary_path = tmp_path / "boundary.gpkg"
    boundary = gpd.GeoDataFrame(
        {"name": ["test"]},
        geometry=[box(100.0, -1.0, 100.2, -0.8)],
        crs="EPSG:4326",
    )
    boundary.to_file(boundary_path, driver="GPKG", index=False)
    pd.DataFrame({
        "latitude": [-0.95],
        "longitude": [100.05],
        "acq_date": ["2024-01-01"],
    }).to_csv(
        firms_dir / "firms_viirs_noaa20_sp_2024-01-01_2024-01-02.csv",
        index=False,
    )
    output = tmp_path / "out" / "firms_grid.csv"

    meta = build_firms_grid_dataset(
        firms_dir, boundary_path, "2024-01-01", "2024-01-03", output
    )

    rows = pd.read_csv(output)
    sidecar = json.loads(output.with_suffix(".meta.json").read_text())
    assert len(rows) == 1
    assert rows.iloc[0]["hotspot_count"] == 1
    assert meta["covered_day_count"] == 2
    assert meta["uncovered_day_count"] == 1
    assert sidecar["covered_date_ranges"] == [["2024-01-01", "2024-01-02"]]
    assert "zero only on covered dates" in sidecar["representation"]
