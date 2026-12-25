import numpy as np
import pandas as pd
import pytest

from ML.CRC.prepare_spatial_dataset import prepare_crc_frame, select_spatial_grid_ids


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
        sample_panel(), peat_attributes=("peat_fraction",), min_segment_days=12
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
    prepared, _ = prepare_crc_frame(panel, min_segment_days=12)
    assert "g1" not in set(prepared.grid_id)
    assert "g2" in set(prepared.grid_id)


def test_missing_dynamic_day_is_not_imputed():
    panel = sample_panel()
    panel.loc[(panel.grid_id == "g1") & (panel.date == pd.Timestamp("2024-01-07")), "tp_daily_mm"] = np.nan
    prepared, _ = prepare_crc_frame(panel, min_segment_days=12)
    assert "g1" not in set(prepared.grid_id)  # neither side of the gap reaches nine complete days


def test_rejects_duplicate_grid_date_keys():
    panel = sample_panel()
    panel = pd.concat([panel, panel.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="Duplicate"):
        prepare_crc_frame(panel, min_segment_days=12)


def test_reports_eligibility_for_every_grid_and_exclusion_reason():
    panel = sample_panel()
    panel.loc[panel.grid_id == "g2", "firms_covered"] = False
    prepared, report = prepare_crc_frame(panel, min_segment_days=12)

    eligibility = {item["grid_id"]: item for item in report["grid_eligibility"]}
    assert set(eligibility) == {"g1", "g2"}
    assert eligibility["g1"]["eligible"] is True
    assert eligibility["g1"]["selected_segment_start"] == "2024-01-01"
    assert eligibility["g1"]["selected_segment_end"] == "2024-01-14"
    assert eligibility["g2"]["eligible"] is False
    assert eligibility["g2"]["reason"] == "no_firms_coverage"
    assert report["eligibility_counts"]["eligible"] == 1
    assert report["eligibility_counts"]["no_firms_coverage"] == 1
    assert set(prepared.grid_id) == {"g1"}


def test_reports_incomplete_observations_separately_from_short_history():
    panel = sample_panel()
    panel.loc[panel.grid_id == "g1", "tp_daily_mm"] = np.nan
    panel.loc[panel.grid_id == "g2", "firms_covered"] = False
    eligible_grid = panel.loc[panel.grid_id == "g2"].copy()
    eligible_grid["grid_id"] = "g3"
    eligible_grid["firms_covered"] = True
    panel = pd.concat([panel, eligible_grid], ignore_index=True)
    _, report = prepare_crc_frame(panel, min_segment_days=12)

    eligibility = {item["grid_id"]: item for item in report["grid_eligibility"]}
    assert set(eligibility) == {"g1", "g2", "g3"}
    assert eligibility["g1"]["reason"] == "no_complete_observations"
    assert eligibility["g1"]["covered_days"] == 14
    assert eligibility["g1"]["complete_days"] == 0
    assert eligibility["g2"]["reason"] == "no_firms_coverage"
    assert eligibility["g3"]["eligible"] is True


def test_reports_insufficient_contiguous_history_after_a_gap():
    panel = sample_panel()
    panel.loc[
        (panel.grid_id == "g1") & (panel.date == pd.Timestamp("2024-01-07")),
        "tp_daily_mm",
    ] = np.nan
    _, report = prepare_crc_frame(panel, min_segment_days=12)

    eligibility = {item["grid_id"]: item for item in report["grid_eligibility"]}
    assert eligibility["g1"]["eligible"] is False
    assert eligibility["g1"]["reason"] == "insufficient_contiguous_history"
    assert eligibility["g1"]["complete_days"] == 13
    assert eligibility["g1"]["longest_segment_days"] == 7


def test_national_grid_selection_is_deterministic_and_spatially_stratified():
    rows = []
    for lat in (-8, -4, 0, 4):
        for lon in (96, 102, 108, 114, 120, 126, 132, 138):
            for index in range(20):
                rows.append({
                    "grid_id": f"{lat}_{lon}_{index:02d}",
                    "centroid_lat": lat + index * 0.01,
                    "centroid_lon": lon + index * 0.01,
                })
    grid = pd.DataFrame(rows)
    first = select_spatial_grid_ids(grid, max_grids=40)
    assert first == select_spatial_grid_ids(grid, max_grids=40)
    assert len(first) == 40
    selected = grid[grid.grid_id.isin(first)]
    assert selected.centroid_lat.nunique() >= 4
    assert selected.centroid_lon.nunique() >= 8


def test_spatial_grid_selection_can_keep_all_candidates_without_cap():
    grid = pd.DataFrame({
        "grid_id": ["a", "b", "c"],
        "centroid_lat": [-5.0, 0.0, 5.0],
        "centroid_lon": [100.0, 115.0, 130.0],
    })
    assert select_spatial_grid_ids(grid) == ["a", "b", "c"]
