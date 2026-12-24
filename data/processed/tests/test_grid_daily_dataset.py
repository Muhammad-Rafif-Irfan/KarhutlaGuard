import pandas as pd
import pytest

from data.processed.build_grid_daily_dataset import build_daily_panel


def base_inputs():
    grid = pd.DataFrame({"grid_id": ["g1", "g2"], "cell_area_km2": [25.0, 20.0]})
    era = pd.DataFrame({
        "grid_id": ["g1", "g2"], "date": ["2024-01-01"] * 2,
        "t2m_00_utc_c": [25.0, 26.0],
    })
    firms = pd.DataFrame({
        "grid_id": ["g1"], "date": ["2024-01-01"], "hotspot_count": [3],
    })
    return grid, era, firms


def test_covered_firms_absence_is_zero():
    grid, era, firms = base_inputs()
    result = build_daily_panel(grid, era, firms, {"2024-01-01"}, "2024-01-01")
    assert result.firms_hotspot_count.tolist() == [3, 0]
    assert result.firms_covered.all()


def test_uncovered_firms_absence_remains_missing():
    grid, era, firms = base_inputs()
    result = build_daily_panel(grid, era, firms, set(), "2024-01-01")
    assert result.firms_hotspot_count.isna().all()
    assert not result.firms_covered.any()


def test_static_features_left_join_without_zero_imputation():
    grid, era, firms = base_inputs()
    peat = pd.DataFrame({"grid_id": ["g1"], "peat_fraction": [0.7]})
    result = build_daily_panel(grid, era, firms, {"2024-01-01"}, "2024-01-01", peat=peat)
    assert result.loc[result.grid_id == "g1", "peat_fraction"].iloc[0] == pytest.approx(0.7)
    assert pd.isna(result.loc[result.grid_id == "g2", "peat_fraction"].iloc[0])


def test_duplicate_era_keys_are_rejected():
    grid, era, firms = base_inputs()
    era = pd.concat([era, era.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate"):
        build_daily_panel(grid, era, firms, set(), "2024-01-01")
