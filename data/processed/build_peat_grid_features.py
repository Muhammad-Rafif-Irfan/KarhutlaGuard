#!/usr/bin/env python3
"""Join harmonized peat attributes to SimU polygons, then area-weight to 5 km grid."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely import STRtree


def _norm(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _find_key(columns, candidates: tuple[str, ...], label: str) -> str:
    normalized = {_norm(c): c for c in columns}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    raise ValueError(f"Could not identify {label} field. Available columns: {list(columns)}")


def load_peat_attributes(workbook: Path, sheet_name: str) -> tuple[pd.DataFrame, str, list[str]]:
    frame = pd.read_excel(workbook, sheet_name=sheet_name, engine="openpyxl")
    frame.columns = [str(c).strip() for c in frame.columns]
    key = _find_key(frame.columns, ("simuid", "simuid1", "simuidcode", "simu_id"), "workbook SimU ID")
    frame[key] = frame[key].astype("string").str.strip()
    if frame[key].isna().any() or frame[key].duplicated().any():
        raise ValueError("Peat workbook SimU identifier must be non-null and unique")
    numeric = []
    for col in frame.columns:
        if col == key:
            continue
        values = pd.to_numeric(frame[col], errors="coerce")
        if values.notna().any() and any(token in _norm(col) for token in
                ("peat", "organic", "mineral", "fraction", "percent", "proportion", "share", "area")):
            frame[col] = values
            numeric.append(col)
    if not numeric:
        raise ValueError(
            "No numeric peat/mineral proportion or area columns found in workbook. "
            f"Columns available: {list(frame.columns)}"
        )
    return frame[[key, *numeric]], key, numeric


def area_weighted_grid_features(
    grid: gpd.GeoDataFrame,
    simu: gpd.GeoDataFrame,
    grid_key: str,
    simu_key: str,
    attributes: list[str],
) -> tuple[pd.DataFrame, dict]:
    if grid.crs is None or simu.crs is None:
        raise ValueError("Both grid and SimU geometry layers must declare a CRS")
    if grid_key not in grid or simu_key not in simu:
        raise ValueError("Missing grid or SimU join key")
    if grid[grid_key].duplicated().any():
        raise ValueError("Target grid IDs must be unique")
    g = grid.to_crs("EPSG:6933").reset_index(drop=True)
    s = simu.to_crs("EPSG:6933").reset_index(drop=True)
    s = s[s.geometry.notna() & ~s.geometry.is_empty].reset_index(drop=True)
    tree = STRtree(g.geometry.to_numpy())
    pairs = tree.query(s.geometry.to_numpy(), predicate="intersects")
    if pairs.size == 0:
        raise ValueError("No intersections between SimU polygons and target grid")
    sim_idx, grid_idx = pairs[0], pairs[1]
    intersections = shapely.intersection(s.geometry.to_numpy()[sim_idx], g.geometry.to_numpy()[grid_idx])
    areas = np.asarray(shapely.area(intersections), dtype=float)
    valid = np.isfinite(areas) & (areas > 0)
    sim_idx, grid_idx, areas = sim_idx[valid], grid_idx[valid], areas[valid]
    joined = pd.DataFrame({
        "grid_id": g[grid_key].astype(str).to_numpy()[grid_idx],
        "intersection_area_m2": areas,
    })
    for col in attributes:
        joined[col] = pd.to_numeric(s.iloc[sim_idx][col].to_numpy(), errors="coerce")
    rows = []
    for grid_id, group in joined.groupby("grid_id", sort=False):
        total_area = float(group["intersection_area_m2"].sum())
        record = {"grid_id": grid_id, "simu_covered_area_km2": total_area / 1e6}
        for col in attributes:
            vals = group[col].to_numpy(dtype=float)
            weights = group["intersection_area_m2"].to_numpy(dtype=float)
            ok = np.isfinite(vals)
            record[col] = float(np.average(vals[ok], weights=weights[ok])) if ok.any() else np.nan
        rows.append(record)
    result = pd.DataFrame(rows).sort_values("grid_id").reset_index(drop=True)
    coverage = {
        "target_grid_cells": int(len(g)),
        "grid_cells_with_simu_overlap": int(result["grid_id"].nunique()),
        "simu_features_used": int(len(s)),
        "intersection_pairs": int(len(areas)),
        "intersection_area_total_km2": float(areas.sum() / 1e6),
        "grid_cells_without_simu_overlap": int(len(g) - result["grid_id"].nunique()),
        "aggregation": "area-weighted mean of numeric peat/mineral attributes across intersecting SimU polygons",
    }
    return result, coverage


def build(grid_path: Path, simu_path: Path, workbook_path: Path, out_path: Path,
          sheet_name: str = "SimU_PeatType_Map") -> dict:
    grid = gpd.read_file(grid_path)
    simu = gpd.read_file(simu_path)
    grid_key = _find_key(grid.columns, ("gridid",), "target grid ID")
    simu_key = _find_key(simu.columns, ("simuid", "simuid1", "simu_id"), "SimU shapefile ID")
    attrs, workbook_key, numeric_attrs = load_peat_attributes(workbook_path, sheet_name)
    simu[simu_key] = simu[simu_key].astype("string").str.strip()
    attrs[workbook_key] = attrs[workbook_key].astype("string").str.strip()
    joined = simu.merge(attrs, left_on=simu_key, right_on=workbook_key, how="left", validate="one_to_one")
    matched = int(joined[numeric_attrs].notna().any(axis=1).sum())
    if matched == 0:
        raise ValueError("No SimU polygons matched workbook peat attributes; check identifier format")
    features, coverage = area_weighted_grid_features(
        grid, joined, grid_key, simu_key, numeric_attrs
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(out_path, index=False, compression="zstd")
    meta = {
        "source_geometry": str(simu_path),
        "source_workbook": str(workbook_path),
        "workbook_sheet": sheet_name,
        "simu_join_key": simu_key,
        "workbook_join_key": workbook_key,
        "peat_numeric_attributes": numeric_attrs,
        "simu_features_total": int(len(simu)),
        "simu_features_with_matching_peat_attributes": matched,
        "simu_features_without_matching_peat_attributes": int(len(simu) - matched),
        "target_grid": str(grid_path),
        "output": str(out_path),
        "units_and_semantics": "Original workbook units retained. Numeric peat/mineral attributes are area-weighted; they are not converted to percentages unless already expressed that way in source.",
        "coverage": coverage,
        "limitations": [
            "SimU peat attributes are harmonized model inputs, not field measurements for each 5 km cell.",
            "Area-weighting assumes each SimU polygon's attribute is spatially uniform within that polygon.",
            "Missing source attributes remain missing; no zero imputation.",
        ],
    }
    out_path.with_suffix(out_path.suffix + ".meta.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
    return meta


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=root / "processed/indonesia_grid_5km.gpkg")
    parser.add_argument("--simu", type=Path, default=root / "geographic/ind_simu_v01/SpatialReference/IND_SimU_v01.shp")
    parser.add_argument("--workbook", type=Path, default=root / "raw/indonesia_peat_dataset_v01.xlsx")
    parser.add_argument("--sheet", default="SimU_PeatType_Map")
    parser.add_argument("--out", type=Path, default=root / "processed/peat_grid_5km.parquet")
    args = parser.parse_args()
    print(json.dumps(build(args.grid, args.simu, args.workbook, args.out, args.sheet), indent=2))


if __name__ == "__main__":
    main()
