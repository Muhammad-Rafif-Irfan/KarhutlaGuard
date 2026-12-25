import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_spatial_runtime import resolve_data_root, validate_runtime_data


def _make_artifact(root: Path, *, end_year=2025, end_month=12, missing_month=None):
    model_dir = root / "model_dataset"
    model_dir.mkdir(parents=True)
    (root / "indonesia_grid_5km.gpkg").write_bytes(b"grid")
    monthly_outputs = []
    for year in range(2024, end_year + 1):
        last_month = end_month if year == end_year else 12
        for month in range(1, last_month + 1):
            key = f"{year}-{month:02d}"
            filename = f"karhutlaguard_grid_daily_{key}.parquet"
            monthly_outputs.append({"month": key, "file": filename})
            if key != missing_month:
                (model_dir / filename).write_bytes(b"parquet-placeholder")
    import calendar
    end_day = calendar.monthrange(end_year, end_month)[1]
    (model_dir / "manifest.json").write_text(json.dumps({
        "grid_cells": 83694,
        "date_range": ["2024-01-01", f"{end_year}-{end_month:02d}-{end_day:02d}"],
        "monthly_outputs": monthly_outputs,
        "peat_features_included": True,
        "worldcover_features_included": True,
    }), encoding="utf-8")


def test_runtime_validator_accepts_complete_extracted_artifact(tmp_path):
    _make_artifact(tmp_path)
    report = validate_runtime_data(resolve_data_root(tmp_path))
    assert report["api_runtime_ready"] is True
    assert report["grid_cells"] == 83694
    assert report["monthly_files"] == 24
    assert report["static_features"] == {"peatland": True, "worldcover": True}


def test_runtime_validator_accepts_2026_extension(tmp_path):
    _make_artifact(tmp_path, end_year=2026, end_month=12)
    report = validate_runtime_data(tmp_path)
    assert report["date_range"] == ["2024-01-01", "2026-12-31"]
    assert report["monthly_files"] == 36


def test_runtime_validator_rejects_missing_monthly_file(tmp_path):
    _make_artifact(tmp_path, missing_month="2025-12")
    with pytest.raises(FileNotFoundError, match="Missing monthly Parquet"):
        validate_runtime_data(tmp_path)


def test_runtime_validator_rejects_incomplete_date_range(tmp_path):
    _make_artifact(tmp_path)
    path = tmp_path / "model_dataset" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["date_range"] = ["2024-01-01", "2025-11-30"]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="final day of a calendar month"):
        validate_runtime_data(tmp_path)


def test_runtime_validator_rejects_unsafe_monthly_filename(tmp_path):
    _make_artifact(tmp_path)
    path = tmp_path / "model_dataset" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["monthly_outputs"][0]["file"] = "../outside.parquet"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsafe monthly filename"):
        validate_runtime_data(tmp_path)


def test_runtime_validator_resolves_repository_style_data_processed_folder(tmp_path):
    nested = tmp_path / "data" / "processed"
    _make_artifact(nested)
    assert resolve_data_root(tmp_path) == nested.resolve()
