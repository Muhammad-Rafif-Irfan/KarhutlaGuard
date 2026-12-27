"""Audit a completed monthly spatial panel and its CRC adapter eligibility."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ML.CRC.prepare_spatial_dataset import DYNAMIC_FEATURES, prepare_crc_frame


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel-dir", type=Path, required=True)
    parser.add_argument("--peat-meta", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--min-segment-days", type=int, default=30)
    args = parser.parse_args()

    paths = sorted(args.panel_dir.glob("karhutlaguard_grid_daily_*.parquet"))
    if not paths:
        raise FileNotFoundError(f"No monthly panel files in {args.panel_dir}")
    frames = [pd.read_parquet(p) for p in paths]
    panel = pd.concat(frames, ignore_index=True)
    if panel.empty:
        raise ValueError("Panel is empty")

    peat_attributes: tuple[str, ...] = ()
    if args.peat_meta and args.peat_meta.exists():
        meta = json.loads(args.peat_meta.read_text(encoding="utf-8"))
        peat_attributes = tuple(meta.get("peat_numeric_attributes", []))

    key_cols = {"grid_id", "date"}
    target = "firms_hotspot_count"
    required = [target, "firms_covered", *DYNAMIC_FEATURES]
    missing_required = sorted(set(required) - set(panel.columns))
    if missing_required:
        raise ValueError(f"Panel missing required columns: {missing_required}")

    panel["grid_id"] = panel.grid_id.astype(str)
    panel["date"] = pd.to_datetime(panel.date, errors="raise").dt.normalize()
    if panel.duplicated(["grid_id", "date"]).any():
        raise ValueError("Duplicate grid_id/date keys")
    numeric_cols = [c for c in panel.columns if c not in key_cols | {"firms_covered"}]
    for col in numeric_cols:
        panel[col] = pd.to_numeric(panel[col], errors="coerce")

    covered = panel.firms_covered.fillna(False).astype(bool)
    observed_target = panel.loc[covered, target].dropna()
    missing_rates = {
        col: float(panel[col].isna().mean())
        for col in numeric_cols
    }
    static_candidates = [
        c for c in panel.columns
        if (c.startswith("wc_") and c.endswith("_fraction")) or c in peat_attributes
        or c in {"centroid_lat", "centroid_lon", "land_fraction"}
    ]
    dynamic_missing = {
        c: float(panel.loc[covered, c].isna().mean()) if covered.any() else None
        for c in DYNAMIC_FEATURES
    }

    # Diagnose whether simultaneous ERA5-Land missingness is spatial or temporal.
    dynamic_complete = np.isfinite(panel[list(DYNAMIC_FEATURES)].to_numpy(dtype=float)).all(axis=1)
    grid_dynamic = panel.assign(_dynamic_complete=dynamic_complete).groupby("grid_id").agg(
        dynamic_complete_days=("_dynamic_complete", "sum"),
        land_fraction=("land_fraction", "first"),
        centroid_lat=("centroid_lat", "first"),
        centroid_lon=("centroid_lon", "first"),
    )
    fully_missing_grids = grid_dynamic.loc[grid_dynamic.dynamic_complete_days.eq(0)]
    partially_missing_grids = grid_dynamic.loc[
        grid_dynamic.dynamic_complete_days.gt(0)
        & grid_dynamic.dynamic_complete_days.lt(panel.date.nunique())
    ]
    complete_grids = grid_dynamic.loc[
        grid_dynamic.dynamic_complete_days.eq(panel.date.nunique())
    ]

    days_by_grid = panel.groupby("grid_id").date.nunique()
    covered_days_by_grid = (
        panel.loc[covered].groupby("grid_id").date.nunique()
        .reindex(days_by_grid.index, fill_value=0)
    )
    complete_rows = covered & panel[target].notna()
    for col in DYNAMIC_FEATURES:
        complete_rows &= np.isfinite(panel[col].to_numpy(dtype=float))
    complete_days_by_grid = panel.loc[complete_rows].groupby("grid_id").size()
    complete_days_by_grid = complete_days_by_grid.reindex(days_by_grid.index, fill_value=0)

    prepared, adapter_report = prepare_crc_frame(
        panel, peat_attributes=peat_attributes,
        min_segment_days=args.min_segment_days,
    )
    segment_lengths = np.asarray(list(adapter_report["segment_days_by_grid"].values()), dtype=int)
    output_target = prepared["hotspot_count"]

    report = {
        "dataset_files": [p.name for p in paths],
        "panel": {
            "rows": int(len(panel)),
            "grid_cells": int(panel.grid_id.nunique()),
            "date_min": panel.date.min().strftime("%Y-%m-%d"),
            "date_max": panel.date.max().strftime("%Y-%m-%d"),
            "unique_dates": int(panel.date.nunique()),
            "duplicate_grid_date_keys": 0,
        },
        "firms_target": {
            "covered_rows": int(covered.sum()),
            "covered_dates": int(panel.loc[covered, "date"].nunique()),
            "non_null_target_rows_when_covered": int(observed_target.size),
            "zero_fraction_when_covered": float((observed_target == 0).mean()) if len(observed_target) else None,
            "positive_rows_when_covered": int((observed_target > 0).sum()),
            "positive_grid_cells": int(panel.loc[covered & (panel[target] > 0), "grid_id"].nunique()),
            "total_detections": int(observed_target.sum()) if len(observed_target) else 0,
            "maximum_grid_day_count": int(observed_target.max()) if len(observed_target) else None,
            "semantics": "VIIRS thermal-anomaly detections, not confirmed fire labels",
        },
        "missing_fraction_by_numeric_column": missing_rates,
        "dynamic_missing_fraction_on_covered_rows": dynamic_missing,
        "era5_spatial_missingness": {
            "grids_with_all_dynamic_features_missing_for_entire_month": int(len(fully_missing_grids)),
            "grids_with_partial_dynamic_missingness": int(len(partially_missing_grids)),
            "grids_with_all_days_dynamic_complete": int(len(complete_grids)),
            "land_fraction_summary_by_group": {
                "fully_missing": fully_missing_grids.land_fraction.describe(percentiles=[.1,.25,.5,.75,.9]).to_dict(),
                "partially_missing": partially_missing_grids.land_fraction.describe(percentiles=[.1,.25,.5,.75,.9]).to_dict(),
                "complete": complete_grids.land_fraction.describe(percentiles=[.1,.25,.5,.75,.9]).to_dict(),
            },
            "fully_missing_land_fraction_below_0_1": int((fully_missing_grids.land_fraction < .1).sum()),
            "fully_missing_land_fraction_below_0_5": int((fully_missing_grids.land_fraction < .5).sum()),
            "fully_missing_land_fraction_at_least_0_5": int((fully_missing_grids.land_fraction >= .5).sum()),
            "sample_fully_missing_grid_ids": fully_missing_grids.index.astype(str).tolist()[:20],
            "interpretation": "Compare groups before deciding whether missingness is spatial/ocean-related or temporal; this is diagnostic, not an imputation rule.",
        },
        "static_candidate_columns": static_candidates,
        "grid_completeness": {
            "grids_with_all_calendar_days": int((days_by_grid >= panel.date.nunique()).sum()),
            "grids_with_at_least_30_covered_days": int((covered_days_by_grid >= 30).sum()),
            "grids_with_at_least_30_complete_target_and_dynamic_days": int((complete_days_by_grid >= 30).sum()),
            "max_complete_days_per_grid": int(complete_days_by_grid.max()) if len(complete_days_by_grid) else 0,
        },
        "crc_adapter": {
            "min_segment_days": int(args.min_segment_days),
            "output_rows": int(adapter_report["output_rows"]),
            "output_grid_cells": int(adapter_report["output_grid_cells"]),
            "excluded_grid_cells": int(len(adapter_report["excluded_grid_cells"])),
            "feature_columns": adapter_report["feature_columns"],
            "static_columns_excluded_due_to_missing_values": adapter_report["static_columns_excluded_due_to_missing_values"],
            "segment_days": {
                "min": int(segment_lengths.min()) if len(segment_lengths) else None,
                "median": float(np.median(segment_lengths)) if len(segment_lengths) else None,
                "max": int(segment_lengths.max()) if len(segment_lengths) else None,
            },
            "prepared_target": {
                "zero_fraction": float((output_target == 0).mean()),
                "positive_rows": int((output_target > 0).sum()),
                "total_detections": int(output_target.sum()),
                "maximum": int(output_target.max()),
            },
        },
        "missingness_policy": "No imputation. FIRMS zeros are valid only on covered dates; missing dynamic observations remain missing; incomplete static columns are excluded by the current CRC adapter.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
