import pandas as pd
import pytest

from data.processed.build_grid_daily_dataset import build_daily_panel


def _grid():
    return pd.DataFrame({"grid_id": ["g1", "g2"], "centroid_lat": [1.0, 2.0]})


def test_missing_era5_grid_cell_is_preserved_as_null_when_firms_date_is_covered():
    date = "2024-01-01"
    era = pd.DataFrame({
        "grid_id": ["g1"],
        "date": [date],
        "t2m_00_utc_c": [30.0],
    })
    firms = pd.DataFrame({
        "grid_id": ["g1"],
        "date": [date],
        "hotspot_count": [2],
    })

    result = build_daily_panel(_grid(), era, firms, {date}, date)

    assert result.loc[result.grid_id == "g1", "t2m_00_utc_c"].iloc[0] == 30.0
    assert pd.isna(result.loc[result.grid_id == "g2", "t2m_00_utc_c"].iloc[0])
    assert result.set_index("grid_id").loc["g1", "firms_hotspot_count"] == 2
    assert result.set_index("grid_id").loc["g2", "firms_hotspot_count"] == 0
    assert result["firms_covered"].all()


def test_missing_era5_day_and_uncovered_firms_day_remain_null():
    date = "2024-01-02"
    era = pd.DataFrame(columns=["grid_id", "date", "t2m_00_utc_c"])
    firms = pd.DataFrame(columns=["grid_id", "date", "hotspot_count"])

    result = build_daily_panel(_grid(), era, firms, set(), date)

    assert result["t2m_00_utc_c"].isna().all()
    assert result["firms_hotspot_count"].isna().all()
    assert not result["firms_covered"].any()


@pytest.mark.parametrize("bad_count", [-1, 1.5])
def test_invalid_firms_counts_are_rejected(bad_count):
    date = "2024-01-01"
    era = pd.DataFrame(columns=["grid_id", "date", "t2m_00_utc_c"])
    firms = pd.DataFrame({
        "grid_id": ["g1"],
        "date": [date],
        "hotspot_count": [bad_count],
    })

    with pytest.raises(ValueError, match="finite, nonnegative integer"):
        build_daily_panel(_grid(), era, firms, {date}, date)
