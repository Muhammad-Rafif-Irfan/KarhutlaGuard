import numpy as np
import pytest

from data.processed.build_worldcover_grid_features import (
    CLASS_NAMES, aggregate_sample, tile_bounds_from_name,
)
from pathlib import Path


def test_worldcover_tile_footprint_from_filename():
    bounds = tile_bounds_from_name(Path("ESA_WorldCover_10m_2021_v200_S03E096_Map.tif"))
    assert bounds.bounds == pytest.approx((96, -3, 99, 0))


def test_class_fractions_sum_to_one_and_nodata_is_excluded():
    values = np.array([[10, 10, 20], [20, 0, 255]], dtype=np.uint8)
    inside = np.ones(values.shape, dtype=bool)
    latitudes = np.full(values.shape, -2.0)
    result = aggregate_sample(values, inside, latitudes, 25.0)
    assert result["valid_pixel_count"] == 4
    assert result["valid_coverage_fraction"] == pytest.approx(4 / 6)
    fractions = [result[f"wc_{name}_fraction"] for name in CLASS_NAMES.values()]
    assert sum(f for f in fractions if np.isfinite(f)) == pytest.approx(1.0)
    assert result["wc_tree_cover_fraction"] == pytest.approx(0.5)
    assert result["wc_shrubland_fraction"] == pytest.approx(0.5)


def test_no_valid_samples_remain_missing():
    values = np.array([[0, 255]], dtype=np.uint8)
    result = aggregate_sample(values, np.ones_like(values, dtype=bool),
                              np.zeros_like(values, dtype=float), 25.0)
    assert result["valid_pixel_count"] == 0
    assert np.isnan(result["wc_tree_cover_fraction"])
