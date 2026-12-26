#!/usr/bin/env python3
"""Create a compact 2026 daily panel for grid cells covered by the national CRC snapshot."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd


def build(source: Path, forecast_path: Path, output: Path) -> dict:
    source = source.resolve()
    model_dir = source / "model_dataset"
    manifest_path = model_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing daily panel manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    snapshot = json.loads(forecast_path.read_text(encoding="utf-8"))
    predictions = snapshot.get("predictions")
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("Forecast snapshot has no prediction rows.")
    grid_ids = sorted({str(row["grid_id"]) for row in predictions if isinstance(row, dict) and row.get("grid_id")})
    if len(grid_ids) < 2:
        raise ValueError("At least two forecast grid IDs are required for the runtime panel.")
    monthly = manifest.get("monthly_outputs")
    if not isinstance(monthly, list) or len(monthly) != 12:
        raise ValueError("Expected exactly 12 monthly outputs for the standalone 2026 panel.")
    output_model = output / "model_dataset"
    output_model.mkdir(parents=True, exist_ok=True)
    written = []
    expected_rows = 0
    for item in monthly:
        filename = item.get("file") if isinstance(item, dict) else None
        month = item.get("month") if isinstance(item, dict) else None
        if not isinstance(filename, str) or Path(filename).name != filename or not isinstance(month, str):
            raise ValueError(f"Invalid monthly manifest entry: {item!r}")
        source_file = model_dir / filename
        if not source_file.is_file():
            raise FileNotFoundError(source_file)
        frame = pd.read_parquet(source_file, filters=[("grid_id", "in", grid_ids)])
        if frame.empty:
            raise ValueError(f"No forecast grid rows found in daily panel month {month}.")
        frame["grid_id"] = frame["grid_id"].astype(str)
        actual_ids = set(frame.grid_id.unique())
        if not actual_ids.issubset(set(grid_ids)):
            raise ValueError(f"Unexpected grid IDs in filtered panel for {month}.")
        target = output_model / filename
        frame.to_parquet(target, index=False, compression="zstd")
        expected_rows += len(frame)
        written.append({"month": month, "file": filename, "rows": int(len(frame))})
    compact = dict(manifest)
    compact["source_grid_cells"] = manifest.get("grid_cells")
    compact["grid_cells"] = len(grid_ids)
    compact["panel_grid_ids"] = grid_ids
    compact["monthly_outputs"] = [{"month": x["month"], "file": x["file"]} for x in written]
    compact["runtime_scope"] = "national_crc_forecast_grid_subset"
    compact["forecast_snapshot_id"] = snapshot.get("snapshot_id")
    compact["forecast_origin_date"] = snapshot.get("origin_date")
    (output_model / "manifest.json").write_text(json.dumps(compact, indent=2) + "\n", encoding="utf-8")
    report = {
        "status": "ready_for_runtime_install",
        "source_grid_cells": manifest.get("grid_cells"),
        "runtime_grid_cells": len(grid_ids),
        "months": len(written),
        "daily_rows": expected_rows,
        "forecast_snapshot_id": snapshot.get("snapshot_id"),
        "output_dir": str(output_model),
        "files": written,
    }
    print(json.dumps(report, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Extracted standalone 2026 artifact root.")
    parser.add_argument("--forecast", type=Path, required=True, help="National CRC snapshot latest.json.")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for compact model_dataset.")
    args = parser.parse_args()
    build(args.source, args.forecast, args.out)


if __name__ == "__main__":
    main()
