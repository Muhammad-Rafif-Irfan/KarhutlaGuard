#!/usr/bin/env python3
"""Validate an extracted KarhutlaGuard spatial runtime artifact."""
from __future__ import annotations

import argparse
import calendar
import json
from datetime import date
from pathlib import Path


EXPECTED_START_DATE = date(2024, 1, 1)


def resolve_data_root(source: Path) -> Path:
    """Accept either the artifact root or a repository-style data/processed root."""
    source = source.expanduser().resolve()
    candidates = [source, source / "data" / "processed"]
    for candidate in candidates:
        if (
            (candidate / "indonesia_grid_5km.gpkg").is_file()
            and (candidate / "model_dataset" / "manifest.json").is_file()
        ):
            return candidate
    raise FileNotFoundError(
        "Could not find indonesia_grid_5km.gpkg and model_dataset/manifest.json "
        f"under {source} (or {source / 'data' / 'processed'})."
    )


def expected_months_for_range(
    date_range: list[str], *, allow_standalone_year: bool = False
) -> tuple[list[str], list[str]]:
    if not isinstance(date_range, list) or len(date_range) != 2:
        raise ValueError("Expected date_range as [start_date, end_date].")
    try:
        start, end = (date.fromisoformat(value) for value in date_range)
    except (TypeError, ValueError):
        raise ValueError("Expected date_range with ISO calendar dates.") from None
    if allow_standalone_year:
        if start != date(start.year, 1, 1) or end != date(start.year, 12, 31):
            raise ValueError("Standalone dataset must cover exactly one full calendar year (Jan 1 through Dec 31).")
    elif start != EXPECTED_START_DATE or end < start:
        raise ValueError("Expected date_range beginning 2024-01-01 and ending after the start date.")
    last_day = calendar.monthrange(end.year, end.month)[1]
    if end.day != last_day:
        raise ValueError("Expected date_range to end on the final day of a calendar month.")
    months = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return months, [start.isoformat(), end.isoformat()]


def validate_runtime_data(data_root: Path, *, allow_standalone_year: bool = False) -> dict:
    """Validate every file the current spatial API requires."""
    data_root = data_root.resolve()
    grid_path = data_root / "indonesia_grid_5km.gpkg"
    model_dir = data_root / "model_dataset"
    manifest_path = model_dir / "manifest.json"
    if not grid_path.is_file():
        raise FileNotFoundError(f"Missing target grid: {grid_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing model manifest: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_months, date_range = expected_months_for_range(
        manifest.get("date_range"), allow_standalone_year=allow_standalone_year
    )
    monthly_outputs = manifest.get("monthly_outputs")
    if not isinstance(monthly_outputs, list):
        raise ValueError("manifest.monthly_outputs must be a list")

    files_by_month: dict[str, str] = {}
    for item in monthly_outputs:
        if not isinstance(item, dict):
            continue
        month, filename = item.get("month"), item.get("file")
        if not isinstance(month, str) or not isinstance(filename, str):
            continue
        if Path(filename).name != filename:
            raise ValueError(f"Unsafe monthly filename for {month}: {filename!r}")
        if month in files_by_month:
            raise ValueError(f"Duplicate monthly manifest entry: {month}")
        files_by_month[month] = filename

    missing_months = [month for month in expected_months if month not in files_by_month]
    unexpected_months = sorted(set(files_by_month) - set(expected_months))
    if missing_months or unexpected_months:
        raise ValueError(
            f"Monthly coverage mismatch; missing={missing_months}, "
            f"unexpected={unexpected_months}"
        )
    missing_files = [
        month for month, filename in files_by_month.items()
        if not (model_dir / filename).is_file()
    ]
    if missing_files:
        raise FileNotFoundError(f"Missing monthly Parquet files: {missing_files}")

    static_features = {
        "peatland": bool(manifest.get("peat_features_included")),
        "worldcover": bool(manifest.get("worldcover_features_included")),
    }
    if not allow_standalone_year and not all(static_features.values()):
        raise ValueError(f"Required static features are not included: {static_features}")
    standalone = allow_standalone_year
    return {
        "dataset_mode": "standalone_calendar_year" if standalone else "historical_extended",
        "data_dir": str(data_root),
        "grid_file": str(grid_path),
        "grid_size_bytes": grid_path.stat().st_size,
        "grid_cells": manifest.get("grid_cells"),
        "date_range": date_range,
        "monthly_files": len(files_by_month),
        "monthly_file_names": [files_by_month[month] for month in expected_months],
        "static_features": static_features,
        "api_runtime_ready": not standalone,
        "forecast_input_ready": True,
        "quality_notes": [
            "FIRMS detections are thermal anomalies, not confirmed fire labels.",
            "The 5 km target grid does not increase ERA5-Land native source resolution.",
            "Missing source coverage remains unknown and is not interpreted as zero.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True,
                        help="Extracted GitHub Actions artifact directory.")
    parser.add_argument("--allow-standalone-year", action="store_true",
                        help="Accept one complete calendar-year artifact without static peatland/WorldCover layers.")
    args = parser.parse_args()
    data_root = resolve_data_root(args.source)
    report = validate_runtime_data(data_root, allow_standalone_year=args.allow_standalone_year)
    print(json.dumps(report, indent=2))
    if report["api_runtime_ready"]:
        print("\nSet this environment variable in the API runtime:")
        print(f"KARHUTLAGUARD_SPATIAL_DATA_DIR={data_root}")
    else:
        print("\nStandalone dataset validated for forecasting only; it is not an API runtime bundle.")


if __name__ == "__main__":
    main()
