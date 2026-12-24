"""Unit tests for historical fetchers and daily national dataset builder."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from data.processed.build_daily_dataset import aggregate_firms_chunks, build_daily_panel
from data.processed.fetch_era5land_history import iter_year_months
from data.processed.fetch_firms_history import iter_date_chunks


def test_iter_date_chunks_covers_two_years_without_gaps():
    chunks = iter_date_chunks(date(2024, 1, 1), date(2025, 12, 31))
    total_days = sum(span for _, span in chunks)
    # 2024 is leap year (366) + 2025 (365) = 731 days
    assert total_days == 731
    assert all(1 <= span <= 5 for _, span in chunks)
    assert chunks[0][0] == date(2024, 1, 1)


def test_iter_year_months_covers_2024_2025():
    months = iter_year_months(2024, 1, 2025, 12)
    assert len(months) == 24
    assert months[0] == (2024, 1)
    assert months[-1] == (2025, 12)


def test_aggregate_firms_keeps_uncovered_dates_nan(tmp_path: Path):
    firms_dir = tmp_path / "firms"
    firms_dir.mkdir()
    # Chunk covers only 2024-01-01..2024-01-03; 2024-01-04..2024-01-05 are uncovered.
    chunk = firms_dir / "firms_viirs_noaa20_sp_2024-01-01_2024-01-03.csv"
    pd.DataFrame({
        "latitude": [-1.0, -2.0, -1.5],
        "longitude": [101.0, 102.0, 103.0],
        "acq_date": ["2024-01-01", "2024-01-01", "2024-01-03"],
    }).to_csv(chunk, index=False)

    counts, files, total_rows = aggregate_firms_chunks(firms_dir, "2024-01-01", "2024-01-05")
    assert files == [chunk.name]
    assert total_rows == 3
    assert counts.loc[pd.Timestamp("2024-01-01")] == 2.0
    # Covered date with no detections is 0.0
    assert counts.loc[pd.Timestamp("2024-01-02")] == 0.0
    assert counts.loc[pd.Timestamp("2024-01-03")] == 1.0
    # Uncovered dates MUST remain NaN
    assert np.isnan(counts.loc[pd.Timestamp("2024-01-04")])
    assert np.isnan(counts.loc[pd.Timestamp("2024-01-05")])


def test_build_daily_panel_writes_csv_and_meta(tmp_path: Path):
    firms_dir = tmp_path / "firms"
    era5_dir = tmp_path / "era5"
    firms_dir.mkdir()
    era5_dir.mkdir()
    out_csv = tmp_path / "out" / "daily.csv"

    meta = build_daily_panel(firms_dir, era5_dir, "2024-01-01", "2024-01-05", out_csv)
    assert out_csv.exists()
    meta_path = out_csv.with_suffix(".meta.json")
    assert meta_path.exists()
    assert meta["n_days"] == 5
    assert meta["complete_rows"] == 0
    assert meta["missing_days_per_column"]["hotspot_count"] == 5
    loaded = json.loads(meta_path.read_text(encoding="utf-8"))
    assert loaded["firms_source"] == "VIIRS_NOAA20_SP"
