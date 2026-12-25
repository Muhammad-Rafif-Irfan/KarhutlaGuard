"""Build a bounded, non-operational CRC Sparse forecast snapshot for the map demo."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

import pandas as pd

from ML.CRC.inference import fit_models, predict_models, evaluate_holdout


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spatial-data-dir", type=Path, default=Path(os.getenv(
        "KARHUTLAGUARD_SPATIAL_DATA_DIR", repo_root / "data" / "processed"
    )))
    parser.add_argument("--bbox", nargs=4, type=float, default=None,
                        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
                        help="Optional WGS84 bounds; omit to cover Indonesia.")
    parser.add_argument("--max-grids", type=int, default=1200,
                        help="Maximum nationally distributed candidate cells before data-quality filtering.")
    parser.add_argument("--train-fraction", type=float, default=0.8)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-segment-days", type=int, default=30)
    parser.add_argument("--allow-standalone-year", action="store_true",
                        help="Validate one standalone calendar-year dataset without requiring peatland/WorldCover.")
    args = parser.parse_args()

    spatial_dir = args.spatial_data_dir.resolve()
    panel_dir = spatial_dir / "model_dataset"
    grid_path = spatial_dir / "indonesia_grid_5km.gpkg"
    manifest_path = panel_dir / "manifest.json"
    peat_meta = spatial_dir / "peat_grid_5km.parquet.meta.json"
    if not manifest_path.is_file() or not grid_path.is_file():
        raise FileNotFoundError("Install the spatial runtime artifact before generating forecasts.")
    validator = repo_root / "backend" / "scripts" / "validate_spatial_runtime.py"
    validation_command = [sys.executable, str(validator), "--source", str(spatial_dir)]
    if args.allow_standalone_year:
        validation_command.append("--allow-standalone-year")
    subprocess.run(validation_command, cwd=repo_root, check=True)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if args.max_grids < 1 or not 0.5 <= args.train_fraction < 1:
        raise ValueError("--max-grids must be positive and --train-fraction must be in [0.5, 1).")
    if args.bbox is not None:
        west, south, east, north = args.bbox
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("--bbox must be valid WGS84 bounds: WEST SOUTH EAST NORTH.")

    output_dir = spatial_dir / "forecasts"
    output_dir.mkdir(parents=True, exist_ok=True)
    prepared_path = output_dir / "crc_daily_demo.parquet"
    prepare = [
        sys.executable, "-m", "ML.CRC.prepare_spatial_dataset",
        "--panel-dir", str(panel_dir), "--grid", str(grid_path),
        "--peat-meta", str(peat_meta), "--out", str(prepared_path),
        "--max-grids", str(args.max_grids),
        "--min-segment-days", str(args.min_segment_days),
    ]
    if args.bbox is not None:
        prepare.extend(["--bbox", *(str(v) for v in args.bbox)])
    subprocess.run(prepare, cwd=repo_root, check=True)
    frame = pd.read_parquet(prepared_path)
    if frame.empty or frame.grid_id.nunique() < 2:
        raise ValueError("The selected area has fewer than two eligible grid cells; widen the bbox.")
    models = fit_models(frame, train_fraction=args.train_fraction, units=None, seed=args.seed)
    _, metrics = evaluate_holdout(frame, models)
    predictions = predict_models(frame, models)
    if predictions.empty:
        raise ValueError("CRC inference returned no forecast rows.")

    predictions = predictions.copy()
    predictions["origin_date"] = pd.to_datetime(predictions.origin_date).dt.strftime("%Y-%m-%d")
    predictions["target_date"] = pd.to_datetime(predictions.target_date).dt.strftime("%Y-%m-%d")
    for column in ("holdout_start", "holdout_end"):
        metrics[column] = pd.to_datetime(metrics[column]).dt.strftime("%Y-%m-%d")
    metrics = metrics.astype(object).where(pd.notna(metrics), None)
    latest_origin = max(predictions["origin_date"])
    snapshot = {
        "schema_version": 1,
        "snapshot_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_version": "crc-sparse-spatial-preview-v1",
        "model": "CRC Sparse",
        "status": "research_preview",
        "operational": False,
        "spatial_validation_complete": False,
        "generation_mode": (
            "standalone_year_spatial_preview" if args.allow_standalone_year
            else "national_spatially_stratified_preview"
        ),
        "dataset_mode": "standalone_calendar_year" if args.allow_standalone_year else "historical_extended",
        "dataset_date_range": manifest.get("date_range"),
        "static_features": {
            "peatland": bool(manifest.get("peat_features_included")),
            "worldcover": bool(manifest.get("worldcover_features_included")),
        },
        "coverage_scope": "Indonesia",
        "origin_date": latest_origin,
        "training_end_date": min(pd.Timestamp(model["train_end_date"]) for model in models.values()).strftime("%Y-%m-%d"),
        "bbox": args.bbox,
        "grid_count": int(predictions.grid_id.nunique()),
        "prediction_count": int(len(predictions)),
        "horizons": ["T+1", "T+3", "T+7"],
        "evaluation": metrics.to_dict(orient="records"),
        "limitations": [
            "Research preview only; not an operational or independently approved forecast.",
            "The national map shows forecast points only where selected cells have sufficient contiguous, complete source data.",
            "Targets are FIRMS VIIRS thermal-anomaly detections, not confirmed fire labels.",
            "Only data-quality-eligible cells from a nationally distributed candidate sample are included; missing cells are unknown, not zero.",
            "ERA5-Land native resolution is not increased by the 5 km target grid.",
            "This snapshot uses only the dataset period recorded in dataset_date_range; it is not merged with the 2024–2025 baseline.",
            "Static peatland and WorldCover covariates are absent when the standalone artifact does not include them.",
            "Holdout metrics are retrospective and do not establish operational skill.",
        ],
        "predictions": [
            {
                "grid_id": str(row.grid_id),
                "origin_date": row.origin_date,
                "target_date": row.target_date,
                "horizon": str(row.horizon),
                "hotspot_count_prediction": round(max(0.0, float(row.hotspot_count_prediction)), 6),
            }
            for row in predictions.itertuples(index=False)
        ],
    }
    output_path = output_dir / "latest.json"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output_dir, delete=False) as handle:
        json.dump(snapshot, handle, indent=2, allow_nan=False)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(output_path)
    print(json.dumps({
        "status": "research_preview",
        "coverage_scope": "Indonesia",
        "snapshot": str(output_path),
        "grid_count": snapshot["grid_count"],
        "prediction_count": snapshot["prediction_count"],
        "origin_date": snapshot["origin_date"],
        "evaluation": snapshot["evaluation"],
        "operational": False,
    }, indent=2))


if __name__ == "__main__":
    main()
