import numpy as np
import pandas as pd
import pytest

from ML.CRC.prepare_spatial_dataset import prepare_crc_frame


def sample_panel():
    dates = pd.date_range("2024-01-01", periods=14)
    rows = []
    for grid_id in ("g1", "g2"):
        for i, date in enumerate(dates):
            rows.append({
                "grid_id": grid_id,
                "date": date,
                "firms_hotspot_count": i % 4,
                "firms_covered": True,
                "t2m_00_utc_c": 25 + i,
                "t2m_12_utc_c": 26 + i,
                "swvl1_00_utc": .2,
                "swvl1_12_utc": .21,
                "tp_daily_mm": float(i),
                "centroid_lat": .5,
                "centroid_lon": 101.0,
                "land_fraction": .9,
                "wc_tree_cover_fraction": .6,
                "peat_fraction": np.nan if grid_id == "g2" else .7,
                "firms_covered_quality": 1,
            })
    return pd.DataFrame(rows)


def test_converts_target_and_drops_incomplete_static_column_without_imputation():
    prepared, report = prepare_crc_frame(
        sample_panel(), peat_attributes=("peat_fraction",), min_segment_days=9
    )
    assert "hotspot_count" in prepared
    assert "firms_hotspot_count" not in prepared
    assert "firms_covered" not in prepared
    assert "peat_fraction" not in prepared
    assert "peat_fraction" in report["static_columns_excluded_due_to_missing_values"]
    assert prepared.groupby("grid_id").size().eq(14).all()


def test_uncovered_days_split_segments_and_are_not_zero_filled():
    panel = sample_panel()
    panel.loc[(panel.grid_id == "g1") & (panel.date == pd.Timestamp("2024-01-07")), "firms_covered"] = False
    prepared, _ = prepare_crc_frame(panel, min_segment_days=9)
    assert "g1" not in set(prepared.grid_id)
    assert "g2" in set(prepared.grid_id)


def test_missing_dynamic_day_is_not_imputed():
    panel = sample_panel()
    panel.loc[(panel.grid_id == "g1") & (panel.date == pd.Timestamp("2024-01-07")), "tp_daily_mm"] = np.nan
    prepared, _ = prepare_crc_frame(panel, min_segment_days=9)
    dates = prepared.loc[prepared.grid_id == "g1", "date"]
    assert dates.max() == pd.Timestamp("2024-01-06")


def test_rejects_duplicate_grid_date_keys():
    panel = sample_panel()
    panel = pd.concat([panel, panel.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="Duplicate"):
        prepare_crc_frame(panel, min_segment_days=9)
