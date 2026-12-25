#!/usr/bin/env python3
"""Validate the extracted KarhutlaGuard spatial runtime artifact.

The API needs only the target-grid GeoPackage and the monthly model panel.
Large intermediate ERA5-Land and static-feature source files are not required
by the current read-only spatial API endpoints.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


EXPECTED_MONTHS = [
    f"{year}-{month:02d}"
    for year in (2024, 2025)
    for month in range(1, 13)
]
EXPECTED_DATE_RANGE = ["2024-01-01", "2025-12-31"]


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


def validate_runtime_data(data_root: Path) -> dict:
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
    if manifest.get("date_range") != EXPECTED_DATE_RANGE:
        raise ValueError(
            f"Expected date_range {EXPECTED_DATE_RANGE}, got {manifest.get('date_range')!r}"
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

    missing_months = [month for month in EXPECTED_MONTHS if month not in files_by_month]
    unexpected_months = sorted(set(files_by_month) - set(EXPECTED_MONTHS))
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
    if not all(static_features.values()):
        raise ValueError(f"Required static features are not included: {static_features}")

    return {
        "data_dir": str(data_root),
        "grid_file": str(grid_path),
        "grid_size_bytes": grid_path.stat().st_size,
        "grid_cells": manifest.get("grid_cells"),
        "date_range": manifest["date_range"],
        "monthly_files": len(files_by_month),
        "monthly_file_names": [files_by_month[month] for month in EXPECTED_MONTHS],
        "static_features": static_features,
        "api_runtime_ready": True,
        "quality_notes": [
            "ERA5-Land precipitation for 2025-12-31 remains missing until the January 2026 source month is acquired.",
            "FIRMS detections are thermal anomalies, not confirmed fire labels.",
            "The 5 km target grid does not increase ERA5-Land native source resolution.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Extracted GitHub Actions artifact directory.",
    )
    args = parser.parse_args()
    data_root = resolve_data_root(args.source)
    report = validate_runtime_data(data_root)
    print(json.dumps(report, indent=2))
    print("\nSet this environment variable in the API runtime:")
    print(f"KARHUTLAGUARD_SPATIAL_DATA_DIR={data_root}")


if __name__ == "__main__":
    main()
