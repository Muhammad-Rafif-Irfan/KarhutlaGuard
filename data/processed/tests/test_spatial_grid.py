from __future__ import annotations

import geopandas as gpd
import pytest
from shapely.geometry import box

from data.processed.build_spatial_grid import (
    GRID_CRS,
    build_grid,
    grid_id_for_indices,
    grid_indices_for_xy,
)


def test_grid_indices_use_floor_for_negative_coordinates():
    assert grid_indices_for_xy(0, 0, 5000) == (0, 0)
    assert grid_indices_for_xy(4999.9, 5000, 5000) == (0, 1)
    assert grid_indices_for_xy(-0.1, -5000.1, 5000) == (-1, -2)


def test_grid_id_is_stable_and_encodes_resolution():
    assert grid_id_for_indices(12, -3, 5000) == "g5k_12_-3"
    assert grid_id_for_indices(12, -3, 2500) == "g2p5k_12_-3"


def test_grid_indices_reject_invalid_values():
    with pytest.raises(ValueError):
        grid_indices_for_xy(float("nan"), 0, 5000)
    with pytest.raises(ValueError):
        grid_indices_for_xy(0, 0, 0)


def test_build_grid_clips_cells_and_records_land_fraction(tmp_path):
    boundary = gpd.GeoDataFrame(
        {"name": ["test"]},
        geometry=[box(0, 0, 7500, 5000)],
        crs=GRID_CRS,
    )
    boundary_path = tmp_path / "boundary.gpkg"
    boundary.to_file(boundary_path, driver="GPKG", index=False)

    grid = build_grid(boundary_path, cell_size_m=5000)

    assert len(grid) == 2
    assert set(grid["grid_id"]) == {"g5k_0_0", "g5k_1_0"}
    assert sorted(grid["land_fraction"].round(3).tolist()) == [0.5, 1.0]
    assert grid.crs.to_epsg() == 4326
    assert (grid.geometry.area > 0).all()
