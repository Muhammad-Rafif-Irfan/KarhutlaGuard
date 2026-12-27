from datetime import date, timedelta

import pytest

from app.manual_crc import ManualDatasetError, forecast_manual_dataset


def make_rows(count=40):
    start = date(2026, 1, 1)
    return [
        {
            "date": (start + timedelta(days=index)).isoformat(),
            "hotspot_count": float(index % 4),
            "temperature_c": 29.0 + (index % 3),
            "humidity_pct": 80.0 - (index % 5),
        }
        for index in range(count)
    ]


def test_manual_crc_returns_three_horizons_from_uploaded_series():
    result = forecast_manual_dataset(make_rows(), latitude=0.5, longitude=101.4)
    assert result["model"] == "CRC Sparse"
    assert result["training_rows"] == 40
    assert [item["horizon"] for item in result["predictions"]] == ["T+1", "T+3", "T+7"]
    assert all(item["series_source"] == "user_uploaded_dataset_only" for item in result["predictions"])
    assert result["operational"] is False


def test_manual_crc_rejects_daily_gaps_instead_of_filling_zero():
    rows = make_rows()
    rows.pop(10)  # Leave a sorted, unique sequence with one missing day.
    with pytest.raises(ManualDatasetError, match="gap"):
        forecast_manual_dataset(rows, latitude=0.5, longitude=101.4)


def test_manual_crc_rejects_partial_optional_feature_column():
    rows = make_rows()
    rows[4]["humidity_pct"] = None
    with pytest.raises(ManualDatasetError, match="humidity_pct"):
        forecast_manual_dataset(rows, latitude=0.5, longitude=101.4)


def test_manual_crc_requires_minimum_daily_rows():
    with pytest.raises(ManualDatasetError, match="30"):
        forecast_manual_dataset(make_rows(20), latitude=0.5, longitude=101.4)
