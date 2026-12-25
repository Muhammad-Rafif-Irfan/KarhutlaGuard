"""Prepare the spatial feature panel for leakage-safe CRC Sparse training.

The adapter translates FIRMS thermal-anomaly counts to the CRC target name,
keeps only explicitly covered FIRMS dates, and never imputes missing values.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .preprocessing import validate_daily_data

KEYS = ["grid_id", "date"]
TARGET_IN = "firms_hotspot_count"
TARGET_OUT = "hotspot_count"
DYNAMIC_FEATURES = (
    "t2m_00_utc_c", "t2m_12_utc_c",
    "swvl1_00_utc", "swvl1_12_utc",
    "tp_daily_mm",
)


def _candidate_features(columns, peat_attributes=()):
    columns = set(columns)
    dynamic = [name for name in DYNAMIC_FEATURES if name in columns]
    if len(dynamic) != len(DYNAMIC_FEATURES):
        missing = sorted(set(DYNAMIC_FEATURES) - columns)
        raise ValueError(f"Missing required ERA5-Land features: {missing}")
    worldcover = sorted(
        name for name in columns
        if name.startswith("wc_") and name.endswith("_fraction")
    )
    geographic = [name for name in ("centroid_lat", "centroid_lon", "land_fraction") if name in columns]
    peat = [name for name in peat_attributes if name in columns]
    return dynamic, list(dict.fromkeys(geographic + worldcover + peat))


def prepare_crc_frame(
    panel: pd.DataFrame,
    peat_attributes=(),
    min_segment_days: int = 30,
) -> tuple[pd.DataFrame, dict]:
    if min_segment_days < 12:
        raise ValueError("min_segment_days must be at least 12 for a default 80/20 chronological split and T+7 training")
    required = set(KEYS + [TARGET_IN, "firms_covered", *DYNAMIC_FEATURES])
    missing = required - set(panel.columns)
    if missing:
        raise ValueError(f"Grid-daily panel is missing columns: {sorted(missing)}")

    dynamic, static_candidates = _candidate_features(panel.columns, peat_attributes)
    data = panel[KEYS + [TARGET_IN, "firms_covered", *dynamic, *static_candidates]].copy()
    data["grid_id"] = data.grid_id.astype(str)
    data["date"] = pd.to_datetime(data.date, errors="raise").dt.normalize()
    if data.duplicated(KEYS).any():
        raise ValueError("Duplicate grid_id/date keys in spatial panel")
    data[TARGET_IN] = pd.to_numeric(data[TARGET_IN], errors="coerce")
    for name in dynamic + static_candidates:
        data[name] = pd.to_numeric(data[name], errors="coerce")

    # Static layers with any missing values are excluded as whole columns.
    # This avoids pretending that absent peat/land-cover coverage is zero.
    static_features = [
        name for name in static_candidates
        if np.isfinite(data[name].to_numpy(dtype=float)).all()
    ]
    dropped_static = sorted(set(static_candidates) - set(static_features))
    feature_cols = dynamic + static_features

    data = data.loc[data.firms_covered.fillna(False).astype(bool)].copy()
    data = data.drop(columns=["firms_covered"])
    data = data.rename(columns={TARGET_IN: TARGET_OUT})
    data = data.sort_values(KEYS, kind="stable").reset_index(drop=True)

    kept = []
    excluded_grids = []
    segment_lengths = {}
    grid_eligibility = []
    all_grid_ids = sorted(panel.grid_id.astype(str).unique())
    covered_groups = {str(grid_id): group.sort_values("date", kind="stable").copy()
                      for grid_id, group in data.groupby("grid_id", sort=False)}
    for grid_id in all_grid_ids:
        group = covered_groups.get(str(grid_id))
        if group is None or group.empty:
            excluded_grids.append(str(grid_id))
            grid_eligibility.append({
                "grid_id": str(grid_id), "eligible": False, "reason": "no_firms_coverage",
                "covered_days": 0, "complete_days": 0, "longest_segment_days": 0,
                "qualifying_segment_count": 0, "selected_segment_start": None,
                "selected_segment_end": None,
            })
            continue

        valid = (
            np.isfinite(group[TARGET_OUT].to_numpy(dtype=float))
            & np.isfinite(group[dynamic].to_numpy(dtype=float)).all(axis=1)
        )
        gaps = group.date.diff().dt.days.ne(1)
        if len(gaps):
            gaps.iloc[0] = True
        segment_ids = (gaps | ~pd.Series(valid, index=group.index)).cumsum()
        segments = [
            segment for _, segment in group.loc[valid].groupby(
                segment_ids.loc[group.index[valid]], sort=False
            )
        ]
        candidates = [segment for segment in segments if len(segment) >= min_segment_days]
        if not candidates:
            excluded_grids.append(str(grid_id))
            longest = max((len(segment) for segment in segments), default=0)
            reason = (
                "no_complete_observations" if not valid.any()
                else "insufficient_contiguous_history"
            )
            grid_eligibility.append({
                "grid_id": str(grid_id), "eligible": False, "reason": reason,
                "covered_days": int(len(group)), "complete_days": int(valid.sum()),
                "longest_segment_days": int(longest), "qualifying_segment_count": 0,
                "selected_segment_start": None, "selected_segment_end": None,
            })
            continue

        # Deterministic tie-break: longest first, then earliest start.
        best = sorted(candidates, key=lambda x: (-len(x), x.date.iloc[0]))[0]
        kept.append(best)
        segment_lengths[str(grid_id)] = int(len(best))
        grid_eligibility.append({
            "grid_id": str(grid_id), "eligible": True, "reason": "eligible",
            "covered_days": int(len(group)), "complete_days": int(valid.sum()),
            "longest_segment_days": int(len(best)),
            "qualifying_segment_count": int(len(candidates)),
            "selected_segment_start": best.date.iloc[0].strftime("%Y-%m-%d"),
            "selected_segment_end": best.date.iloc[-1].strftime("%Y-%m-%d"),
        })

    if not kept:
        raise ValueError(
            "No grid cell has a sufficiently long continuous run of covered, "
            "complete target and ERA5-Land observations."
        )
    result = pd.concat(kept, ignore_index=True)
    result = result[KEYS + [TARGET_OUT] + feature_cols]
    result = validate_daily_data(result)
    report = {
        "input_rows": int(len(panel)),
        "output_rows": int(len(result)),
        "input_grid_cells": int(panel.grid_id.nunique()),
        "output_grid_cells": int(result.grid_id.nunique()),
        "excluded_grid_cells": excluded_grids,
        "min_segment_days": int(min_segment_days),
        "segment_days_by_grid": segment_lengths,
        "grid_eligibility": grid_eligibility,
        "eligibility_counts": {
            "eligible": sum(item["eligible"] for item in grid_eligibility),
            "no_firms_coverage": sum(item["reason"] == "no_firms_coverage" for item in grid_eligibility),
            "no_complete_observations": sum(item["reason"] == "no_complete_observations" for item in grid_eligibility),
            "insufficient_contiguous_history": sum(item["reason"] == "insufficient_contiguous_history" for item in grid_eligibility),
        },
        "feature_columns": feature_cols,
        "static_columns_excluded_due_to_missing_values": dropped_static,
        "target": "FIRMS VIIRS thermal-anomaly detections; not confirmed fire labels",
        "missing_policy": "No imputation. Uncovered FIRMS dates and incomplete dynamic-feature dates are excluded; each retained grid uses its longest consecutive complete segment.",
    }
    return result, report


def select_spatial_grid_ids(grid: pd.DataFrame, max_grids: int | None = None, bbox=None) -> list[str]:
    """Select grid candidates across Indonesia using deterministic spatial strata."""
    candidates = grid.copy()
    if bbox is not None:
        west, south, east, north = bbox
        if not (west < east and south < north):
            raise ValueError("--bbox must be WEST SOUTH EAST NORTH with increasing bounds")
        candidates = candidates.loc[candidates.centroid_lon.between(west, east) & candidates.centroid_lat.between(south, north)]
    if candidates.empty:
        raise ValueError("No target grid centroids fall within the requested selection")
    candidates["grid_id"] = candidates.grid_id.astype(str)
    if max_grids is None or len(candidates) <= max_grids:
        return sorted(candidates.grid_id.unique().tolist())
    if max_grids < 1:
        raise ValueError("--max-grids must be positive")
    candidates = candidates.assign(
        _lat_bin=pd.cut(candidates.centroid_lat, bins=np.arange(-12, 10, 2), include_lowest=True),
        _lon_bin=pd.cut(candidates.centroid_lon, bins=np.arange(94, 145, 3), include_lowest=True),
    )
    groups = [g.sort_values("grid_id", kind="stable") for _, g in candidates.groupby(["_lat_bin", "_lon_bin"], observed=True, sort=True)]
    sizes = np.asarray([len(g) for g in groups], dtype=float)
    raw = max_grids * sizes / sizes.sum()
    quotas = np.floor(raw).astype(int)
    for index in np.argsort(-(raw - quotas), kind="stable")[:max_grids - int(quotas.sum())]:
        quotas[index] += 1
    if max_grids >= len(groups):
        for index in np.flatnonzero(quotas == 0):
            donor = int(np.argmax(quotas))
            if quotas[donor] <= 1:
                break
            quotas[donor] -= 1
            quotas[index] = 1
    selected = []
    for group, quota in zip(groups, quotas):
        if quota > 0:
            positions = np.linspace(0, len(group) - 1, int(quota)).round().astype(int)
            selected.extend(group.iloc[positions].grid_id.tolist())
    return sorted(set(selected))


def main() -> None:
    base = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel-dir", type=Path, default=base / "data/processed/model_dataset")
    parser.add_argument("--grid", type=Path, default=base / "data/processed/indonesia_grid_5km.gpkg")
    parser.add_argument("--peat-meta", type=Path, default=base / "data/processed/peat_grid_5km.parquet.meta.json")
    parser.add_argument("--out", type=Path, default=base / "data/processed/crc_daily_dataset.parquet")
    parser.add_argument("--min-segment-days", type=int, default=30)
    parser.add_argument("--max-grids", type=int, default=None, help="Deterministically cap selected cells for a bounded regional MVP run.")
    parser.add_argument(
        "--bbox", nargs=4, type=float, metavar=("WEST", "SOUTH", "EAST", "NORTH"),
        help="Optional geographic bounds used to select grid cells by centroid.",
    )
    args = parser.parse_args()

    import geopandas as gpd
    grid_path = args.grid
    grid = gpd.read_file(grid_path)
    if grid.crs is None:
        raise ValueError("Target grid has no CRS")
    selected = select_spatial_grid_ids(grid, args.max_grids, args.bbox)

    paths = sorted(args.panel_dir.glob("karhutlaguard_grid_daily_*.parquet"))
    if not paths:
        raise FileNotFoundError(f"No monthly panel Parquet files found in {args.panel_dir}")
    frames = [pd.read_parquet(path, filters=[("grid_id", "in", selected)]) for path in paths]
    panel = pd.concat(frames, ignore_index=True)
    peat_attributes = ()
    if args.peat_meta.exists():
        meta = json.loads(args.peat_meta.read_text(encoding="utf-8"))
        peat_attributes = tuple(meta.get("peat_numeric_attributes", []))
    prepared, report = prepare_crc_frame(panel, peat_attributes, args.min_segment_days)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    prepared.to_parquet(args.out, index=False, compression="zstd")
    report["output_file"] = str(args.out)
    report["selection"] = {
        "scope": "national" if args.bbox is None else "bounded",
        "bbox_wsen": args.bbox,
        "strategy": "deterministic_spatial_strata" if args.max_grids is not None else "all_grid_cells",
        "selected_grid_cells_before_completeness_filter": len(selected),
    }
    args.out.with_suffix(args.out.suffix + ".meta.json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
