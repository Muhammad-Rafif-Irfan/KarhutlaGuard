import numpy as np
import pytest

from data.processed.build_era5land_grid_mapping import nearest_source_cells


def test_nearest_source_cell_is_selected_by_geographic_distance():
    indices, distances = nearest_source_cells(
        target_lon=np.array([100.02, 110.0]),
        target_lat=np.array([0.0, 0.0]),
        source_lon=np.array([100.0, 101.0, 110.1]),
        source_lat=np.array([0.0, 0.0, 0.0]),
    )
    assert indices.tolist() == [0, 2]
    assert distances[0] == pytest.approx(2.22, abs=0.1)
    assert distances[1] == pytest.approx(11.12, abs=0.1)


def test_nearest_source_handles_antimeridian():
    indices, distances = nearest_source_cells(
        target_lon=np.array([-179.9]),
        target_lat=np.array([0.0]),
        source_lon=np.array([179.9, 0.0]),
        source_lat=np.array([0.0, 0.0]),
    )
    assert indices.tolist() == [0]
    assert distances[0] == pytest.approx(22.24, abs=0.2)


def test_nearest_source_rejects_non_finite_targets():
    with pytest.raises(ValueError, match="non-finite"):
        nearest_source_cells(
            target_lon=np.array([np.nan]),
            target_lat=np.array([0.0]),
            source_lon=np.array([100.0]),
            source_lat=np.array([0.0]),
        )
