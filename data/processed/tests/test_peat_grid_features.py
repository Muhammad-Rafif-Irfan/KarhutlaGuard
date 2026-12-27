import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from data.processed.build_peat_grid_features import area_weighted_grid_features, _find_key


def test_identifier_detection_ignores_punctuation():
    assert _find_key(["FID", "SimU_ID", "other"], ("simuid", "simu_id"), "SimU") == "SimU_ID"


def test_area_weighted_attributes_across_simu_polygons():
    grid = gpd.GeoDataFrame(
        {"grid_id": ["g5k_0_0"]},
        geometry=[box(0, 0, 1000, 1000)],
        crs="EPSG:6933",
    )
    simu = gpd.GeoDataFrame(
        {"SimUID": ["A", "B"], "PeatFraction": [0.2, 0.8]},
        geometry=[box(0, 0, 500, 1000), box(500, 0, 1000, 1000)],
        crs="EPSG:6933",
    )
    result, coverage = area_weighted_grid_features(
        grid, simu, "grid_id", "SimUID", ["PeatFraction"]
    )
    assert result.loc[0, "PeatFraction"] == pytest.approx(0.5)
    assert result.loc[0, "simu_covered_area_km2"] == pytest.approx(1.0)
    assert coverage["grid_cells_with_simu_overlap"] == 1


def test_missing_simu_overlap_is_not_filled():
    grid = gpd.GeoDataFrame(
        {"grid_id": ["covered", "uncovered"]},
        geometry=[box(0, 0, 1000, 1000), box(2000, 0, 3000, 1000)],
        crs="EPSG:6933",
    )
    simu = gpd.GeoDataFrame(
        {"SimUID": ["A"], "PeatFraction": [0.3]},
        geometry=[box(0, 0, 1000, 1000)],
        crs="EPSG:6933",
    )
    result, coverage = area_weighted_grid_features(
        grid, simu, "grid_id", "SimUID", ["PeatFraction"]
    )
    assert result.loc[result.grid_id == "covered", "PeatFraction"].iloc[0] == pytest.approx(0.3)
    assert "uncovered" not in set(result.grid_id)
    assert coverage["grid_cells_without_simu_overlap"] == 1
