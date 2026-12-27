from pathlib import Path
from datetime import date
from functools import lru_cache
import os
import csv
import json

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal

app = FastAPI(title="KarhutlaGuard Demo API", version="0.1.0")
cors_origins = [origin.strip() for origin in os.getenv("KARHUTLAGUARD_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
FIXTURE = Path(__file__).resolve().parents[2] / "data" / "demo" / "observations.csv"
MANIFEST = Path(__file__).resolve().parents[2] / "data" / "manifest.json"


class DemoRecord(BaseModel):
    id: str
    region: str
    latitude: float
    longitude: float
    day: int
    synthetic_activity_index: float
    type: Literal["synthetic_demo"] = "synthetic_demo"
    status: Literal["demo_only"] = "demo_only"


class ObservedRecord(BaseModel):
    """Schema reserved for sourced records; this demo never returns one."""
    type: Literal["observed"] = "observed"
    status: Literal["observed"] = "observed"
    source: str
    timestamp: str
    latitude: float
    longitude: float


class PredictedRecord(BaseModel):
    type: Literal["predicted"] = "predicted"
    status: Literal["predicted"] = "predicted"
    horizon: Literal["T+1", "T+3", "T+7"]
    region: str
    value: float


class ObservationResponse(BaseModel):
    type: str = "synthetic_demo"
    status: str = "demo_only"
    records: list[DemoRecord]


class ForecastResponse(BaseModel):
    type: Literal["predicted"] = "predicted"
    status: Literal["unavailable"] = "unavailable"
    records: list[PredictedRecord] = Field(default_factory=list)
    message: str = "No forecast model is configured."


class ScenarioRequest(BaseModel):
    rainfall_change_pct: float = Field(ge=-100, le=100, default=0)
    illustrative_toy_demo: bool = False


class ScenarioResponse(BaseModel):
    type: Literal["simulated"] = "simulated"
    status: Literal["unavailable", "illustrative"]
    disclaimer: str
    result: dict[str, float] | None = None


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/status")
def status():
    return {"mode": "synthetic_demo", "operational": False, "forecast_generation": "scheduled_only", "latest_snapshot": None}


@app.get("/api/observations", response_model=ObservationResponse)
def observations():
    with FIXTURE.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    records = [DemoRecord(id=row["id"], region=row["region"], latitude=float(row["latitude"]), longitude=float(row["longitude"]), day=int(row["day"]), synthetic_activity_index=float(row["synthetic_activity_index"])) for row in rows]
    return ObservationResponse(records=records)


@app.get("/api/forecast/horizons")
def horizons():
    snapshot = _read_forecast_snapshot()
    available = {
        item.get("horizon") for item in (snapshot or {}).get("predictions", [])
        if isinstance(item, dict)
    }
    return {"items": [
        {"horizon": horizon, "status": "research_preview" if horizon in available else "pending",
         "supported": horizon in available}
        for horizon in ("T+1", "T+3", "T+7")
    ]}


@app.get("/api/forecast/latest")
def latest_forecast():
    snapshot = _read_forecast_snapshot()
    if snapshot is None:
        return ForecastResponse()
    return {
        "type": "predicted",
        "status": "research_preview",
        "operational": False,
        "records": snapshot["predictions"],
        "message": "National research-preview estimates are available only for cells with sufficient source data; not an operational forecast.",
        "snapshot_id": snapshot["snapshot_id"],
        "model_version": snapshot["model_version"],
    }

@app.post("/api/scenario", response_model=ScenarioResponse)
def scenario(request: ScenarioRequest):
    if not request.illustrative_toy_demo:
        return ScenarioResponse(status="unavailable", disclaimer="No validated model is configured; scenario analysis is unavailable.")
    return ScenarioResponse(status="illustrative", disclaimer="Hypothetical toy arithmetic only; this is not a forecast or causal estimate.", result={"rainfall_change_pct": request.rainfall_change_pct, "illustrative_index_delta": round(-request.rainfall_change_pct * 0.002, 3)})



class DataSourceRecord(BaseModel):
    name: str
    status: str
    source: str | None = None
    product_version: str | None = None
    path: str | None = None
    temporal_coverage: str | None = None
    spatial_resolution: str | None = None
    record_count: int | None = None
    caveats: str | None = None


class DataSourcesResponse(BaseModel):
    status: Literal["catalog_available"] = "catalog_available"
    provenance_file: str = "data/manifest.json"
    sources: list[DataSourceRecord]


@app.get("/api/data/sources", response_model=DataSourcesResponse)
def data_sources():
    """Expose source provenance and limitations without implying data readiness."""
    with MANIFEST.open(encoding="utf-8") as source:
        manifest = json.load(source)

    records = []
    for item in manifest.get("datasets", []):
        records.append(DataSourceRecord(
            name=item["name"],
            status=item["status"],
            source=item.get("source"),
            product_version=item.get("product_version"),
            path=item.get("path"),
            temporal_coverage=item.get("temporal_coverage"),
            spatial_resolution=item.get("spatial_resolution"),
            record_count=item.get("record_count"),
            caveats=item.get("gaps_and_caveats"),
        ))
    return DataSourcesResponse(sources=records)


FIRMS_FILES = {
    "NOAA-20": Path(__file__).resolve().parents[2] / "data" / "raw" / "firms_viirs_noaa20_nrt_recent.csv",
    "NOAA-21": Path(__file__).resolve().parents[2] / "data" / "raw" / "firms_viirs_noaa21_nrt_recent.csv",
}


@lru_cache(maxsize=1)
def _load_firms_rows():
    """Read the small acquired FIRMS CSV files once per backend process."""
    records = {}
    for sensor, path in FIRMS_FILES.items():
        rows = []
        if path.exists():
            with path.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        records[sensor] = rows
    return records


@app.get("/api/observations/firms")
def firms_observations(
    start_date: str | None = None,
    end_date: str | None = None,
    satellite: Literal["ALL", "NOAA-20", "NOAA-21"] = "ALL",
    response: Response,
):
    """Return the bounded, acquired FIRMS sample as GeoJSON; detections are not confirmed fires."""
    from datetime import date

    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Dates must use YYYY-MM-DD format.")
    if start and end and start > end:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="start_date must not be after end_date.")

    selected = _load_firms_rows().items() if satellite == "ALL" else [(satellite, _load_firms_rows()[satellite])]
    features = []
    source_counts = {}
    available_dates = set()
    for sensor, rows in selected:
        count = 0
        for row in rows:
            acquired_date = date.fromisoformat(row["acq_date"])
            available_dates.add(acquired_date.isoformat())
            if start and acquired_date < start:
                continue
            if end and acquired_date > end:
                continue
            longitude, latitude = float(row["longitude"]), float(row["latitude"])
            properties = {
                "acq_date": row["acq_date"],
                "acq_time": row["acq_time"],
                "satellite": sensor,
                "confidence": row.get("confidence"),
                "frp": float(row["frp"]) if row.get("frp") else None,
                "daynight": row.get("daynight"),
                "source_product": row.get("version"),
                "record_type": "satellite_hotspot_detection",
            }
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
                "properties": properties,
            })
            count += 1
        source_counts[sensor] = count

    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    return {
        "type": "FeatureCollection",
        "status": "acquired_limited_sample",
        "record_type": "satellite_hotspot_detection",
        "is_confirmed_fire": False,
        "source": "NASA FIRMS VIIRS NRT",
        "sensors": source_counts,
        "available_dates": sorted(available_dates),
        "filters": {"start_date": start_date, "end_date": end_date, "satellite": satellite},
        "feature_count": len(features),
        "coverage_note": "Only dates present in the acquired five-day CSV samples are represented. This is not live or complete national coverage.",
        "features": features,
    }


def _read_forecast_snapshot():
    from fastapi import HTTPException

    snapshot_path = SPATIAL_DATA_DIR / "forecasts" / "latest.json"
    if not snapshot_path.is_file():
        return None
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="The forecast snapshot is unreadable.")
    required = {"schema_version", "snapshot_id", "created_at", "model_version", "predictions", "horizons"}
    if not isinstance(snapshot, dict) or not required.issubset(snapshot):
        raise HTTPException(status_code=503, detail="The forecast snapshot has an invalid schema.")
    if snapshot.get("schema_version") != 1 or not isinstance(snapshot.get("predictions"), list):
        raise HTTPException(status_code=503, detail="The forecast snapshot has an unsupported schema version.")
    return snapshot


@app.get("/api/forecast/readiness")
def forecast_readiness():
    """Expose published research-preview readiness; never trigger inference from the API."""
    snapshot = _read_forecast_snapshot()
    if snapshot is None:
        return {
            "status": "pending",
            "forecast_available": False,
            "operational": False,
            "generation_mode": "national_spatially_stratified_preview",
            "latest_snapshot": None,
            "spatial_validation_complete": False,
            "horizons": [
                {"horizon": horizon, "status": "pending", "supported": False, "snapshot_available": False}
                for horizon in ("T+1", "T+3", "T+7")
            ],
            "blockers": [
                "No forecast snapshot has been generated for this runtime.",
                "Install the spatial artifact and generate the national preview for eligible cells.",
                "Research-preview outputs are not operational forecasts or independently approved.",
            ],
            "message": "Forecasts are not available until a national spatial snapshot is generated.",
        }
    predictions = snapshot["predictions"]
    available_horizons = {item.get("horizon") for item in predictions if isinstance(item, dict)}
    horizons = [
        {
            "horizon": horizon,
            "status": "research_preview" if horizon in available_horizons else "unavailable",
            "supported": horizon in available_horizons,
            "snapshot_available": horizon in available_horizons,
        }
        for horizon in ("T+1", "T+3", "T+7")
    ]
    return {
        "status": "research_preview",
        "forecast_available": bool(predictions),
        "operational": False,
        "generation_mode": snapshot.get("generation_mode", "manual_bounded_snapshot"),
        "latest_snapshot": {
            "id": snapshot["snapshot_id"],
            "created_at": snapshot["created_at"],
            "model_version": snapshot["model_version"],
            "origin_date": snapshot.get("origin_date"),
            "grid_count": snapshot.get("grid_count"),
            "prediction_count": snapshot.get("prediction_count"),
        },
        "spatial_validation_complete": False,
        "horizons": horizons,
        "blockers": [
            "Research preview only; independent spatial validation and operational approval are incomplete.",
            "Predictions estimate FIRMS thermal-anomaly detections, not confirmed fires.",
            "Only selected eligible grid cells inside the snapshot bbox are covered.",
        ],
        "evaluation": snapshot.get("evaluation", []),
        "limitations": snapshot.get("limitations", []),
        "message": "A bounded CRC Sparse research-preview snapshot is available. It is not an operational fire forecast.",
    }


@app.get("/api/forecast/grid")
def forecast_grid(
    bbox: str,
    horizon: Literal["T+1", "T+3", "T+7"] = "T+1",
    limit: int = 1800,
):
    """Join national eligible forecast records to target-grid centroids for map points."""
    from fastapi import HTTPException
    try:
        bounds = tuple(float(value.strip()) for value in bbox.split(","))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="bbox must be min_lon,min_lat,max_lon,max_lat.")
    if len(bounds) != 4:
        raise HTTPException(status_code=422, detail="bbox must contain exactly four coordinates.")
    west, south, east, north = bounds
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise HTTPException(status_code=422, detail="bbox coordinates must be valid WGS84 bounds.")
    if not 1 <= limit <= 5000:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 5000.")

    snapshot = _read_forecast_snapshot()
    if snapshot is None:
        raise HTTPException(status_code=404, detail="No forecast snapshot has been generated.")
    rows = [
        item for item in snapshot["predictions"]
        if isinstance(item, dict) and item.get("horizon") == horizon
    ]
    if not rows:
        raise HTTPException(status_code=404, detail=f"No {horizon} forecast records are available.")
    grid_path = SPATIAL_DATA_DIR / "indonesia_grid_5km.gpkg"
    if not grid_path.is_file():
        raise HTTPException(status_code=503, detail="The spatial grid artifact is not installed.")
    try:
        import geopandas as gpd
        import pandas as pd
        grid = gpd.read_file(grid_path, bbox=bounds)
        if "grid_id" not in grid.columns:
            raise ValueError("The spatial grid has no grid_id field.")
        grid["grid_id"] = grid["grid_id"].astype(str)
        if grid.crs is None:
            raise ValueError("The spatial grid has no CRS.")
        if grid.crs.to_string() != "EPSG:4326":
            grid = grid.to_crs("EPSG:4326")
        forecast = pd.DataFrame(rows)
        if forecast.empty or forecast.duplicated("grid_id").any():
            raise ValueError("The snapshot contains duplicate or empty grid predictions for this horizon.")
        joined = grid.merge(forecast, on="grid_id", how="inner")
        joined = joined.sort_values("grid_id")
        truncated = len(joined) > limit
        joined = joined.head(limit)
        properties = [
            column for column in (
                "grid_id", "grid_col", "grid_row", "cell_size_m", "cell_area_km2",
                "land_fraction", "centroid_lon", "centroid_lat", "origin_date",
                "target_date", "horizon", "hotspot_count_prediction",
            ) if column in joined.columns
        ]
        if "centroid_lon" in joined and "centroid_lat" in joined:
            longitude, latitude = joined["centroid_lon"], joined["centroid_lat"]
        else:
            projected_centroids = joined.to_crs(joined.estimate_utm_crs()).geometry.centroid.to_crs("EPSG:4326")
            longitude, latitude = projected_centroids.x, projected_centroids.y
        points = gpd.GeoDataFrame(
            joined[properties].copy(),
            geometry=gpd.points_from_xy(longitude, latitude),
            crs="EPSG:4326",
        )
        geojson = json.loads(points.to_json(drop_id=True))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not build forecast grid: {exc}")
    return {
        "type": "FeatureCollection",
        "status": "research_preview",
        "operational": False,
        "snapshot_id": snapshot["snapshot_id"],
        "model_version": snapshot["model_version"],
        "horizon": horizon,
        "origin_date": snapshot.get("origin_date"),
        "feature_count": len(geojson["features"]),
        "truncated": truncated,
        "features": geojson["features"],
        "semantics": {
            "hotspot_count_prediction": "CRC Sparse estimate of next-horizon FIRMS thermal-anomaly detections; not a confirmed-fire count or risk probability.",
            "coverage": "Only data-quality-eligible cells represented in the national snapshot have points. Missing cells are unknown, not zero.",
        },
    }

@app.get("/api/insights/firms")
def firms_insights(
    start_date: str | None = None,
    end_date: str | None = None,
    satellite: Literal["ALL", "NOAA-20", "NOAA-21"] = "ALL",
):
    """Aggregate the acquired FIRMS sample for descriptive insights only."""
    from datetime import date
    from collections import defaultdict
    from fastapi import HTTPException

    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError:
        raise HTTPException(status_code=422, detail="Dates must use YYYY-MM-DD format.")
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start_date must not be after end_date.")

    selected = FIRMS_FILES.items() if satellite == "ALL" else [(satellite, FIRMS_FILES[satellite])]
    daily = defaultdict(lambda: {"date": "", "count": 0, "noaa20": 0, "noaa21": 0, "frp_sum": 0.0, "frp_count": 0})
    daynight = {"D": 0, "N": 0, "unknown": 0}
    total = 0
    frp_values = []
    dates_present = set()
    for sensor, path in selected:
        if not path.exists():
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                acquired = date.fromisoformat(row["acq_date"])
                if (start and acquired < start) or (end and acquired > end):
                    continue
                key = acquired.isoformat()
                dates_present.add(key)
                bucket = daily[key]
                bucket["date"] = key
                bucket["count"] += 1
                bucket["noaa20" if sensor == "NOAA-20" else "noaa21"] += 1
                total += 1
                dn = (row.get("daynight") or "").upper()
                daynight[dn if dn in ("D", "N") else "unknown"] += 1
                raw_frp = row.get("frp")
                if raw_frp:
                    try:
                        value = float(raw_frp)
                    except ValueError:
                        continue
                    if value >= 0 and value == value and value != float("inf"):
                        bucket["frp_sum"] += value
                        bucket["frp_count"] += 1
                        frp_values.append(value)

    daily_rows = []
    for key in sorted(daily):
        item = daily[key]
        daily_rows.append({
            "date": key,
            "detections": item["count"],
            "noaa20": item["noaa20"],
            "noaa21": item["noaa21"],
            "mean_frp_mw": round(item["frp_sum"] / item["frp_count"], 3) if item["frp_count"] else None,
        })
    return {
        "status": "descriptive_acquired_sample",
        "record_type": "satellite_hotspot_detection",
        "is_confirmed_fire": False,
        "sample_scope": "committed_acquired_five_day_csv",
        "filters": {"start_date": start_date, "end_date": end_date, "satellite": satellite},
        "total_detections": total,
        "dates_with_records": sorted(dates_present),
        "daily": daily_rows,
        "daynight": daynight,
        "mean_frp_mw": round(sum(frp_values) / len(frp_values), 3) if frp_values else None,
        "coverage_note": "Counts describe only rows in the acquired sample. A date absent from this response is unknown, not zero activity; detections are not confirmed fires.",
    }

# Spatial preprocessing artifacts are produced by GitHub Actions and must be
# explicitly installed/mounted before the API can serve them. The API never
# treats an Actions artifact's existence as proof that it is deployed.
SPATIAL_DATA_DIR = Path(
    os.getenv("KARHUTLAGUARD_SPATIAL_DATA_DIR", str(Path(__file__).resolve().parents[2] / "data" / "processed"))
)


@app.get("/api/spatial/readiness")
def spatial_readiness():
    """Report installed grid and daily-panel coverage without assuming one year only."""
    model_dir = SPATIAL_DATA_DIR / "model_dataset"
    manifest_path = model_dir / "manifest.json"
    grid_path = SPATIAL_DATA_DIR / "indonesia_grid_5km.gpkg"
    base = {
        "grid_available": grid_path.is_file(),
        "grid_cells": None,
        "date_range": None,
        "months_available": [],
        "expected_months": 0,
        "static_features": {"peatland": None, "worldcover": None},
        "map_layer_available": grid_path.is_file(),
        "limitations": [
            "The installed daily panel is a compact subset for forecast-covered grid cells, not the full national grid.",
            "Peatland and WorldCover may be absent from the standalone 2026 bundle.",
            "A 5 km target grid does not imply 5 km native resolution for source datasets.",
            "FIRMS detections are thermal anomalies, not confirmed fires.",
        ],
    }
    if not grid_path.is_file():
        return {
            **base,
            "status": "artifact_not_installed",
            "available": False,
            "panel_available": False,
            "message": "The 5 km target-grid geometry is not installed in this API runtime.",
        }
    if not manifest_path.is_file():
        return {
            **base,
            "status": "grid_and_forecast_preview_only",
            "available": False,
            "panel_available": False,
            "message": "Grid geometry and forecast preview are installed, but the daily per-grid panel is not installed.",
        }
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {
            **base,
            "status": "invalid_manifest",
            "available": False,
            "panel_available": False,
            "message": "The daily panel manifest is unreadable; grid geometry and the precomputed forecast may still be available.",
        }

    date_range = manifest.get("date_range")
    try:
        if not isinstance(date_range, list) or len(date_range) != 2:
            raise ValueError("date_range must contain start and end dates")
        start = date.fromisoformat(date_range[0])
        end = date.fromisoformat(date_range[1])
        if start > end:
            raise ValueError("date_range is reversed")
    except (TypeError, ValueError):
        return {
            **base,
            "status": "invalid_manifest",
            "available": False,
            "panel_available": False,
            "message": "The installed manifest has an invalid date range.",
        }

    expected = []
    # Readiness is evaluated against the full calendar years touched by the panel.
    # A manifest covering only January must still report February–December as missing.
    cursor = date(start.year, 1, 1)
    final_month = date(end.year, 12, 1)
    while cursor <= final_month:
        expected.append(cursor.strftime("%Y-%m"))
        cursor = date(cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1)

    monthly_outputs = manifest.get("monthly_outputs", [])
    monthly_files = {
        item.get("month"): item.get("file")
        for item in monthly_outputs if isinstance(item, dict)
        and isinstance(item.get("month"), str)
        and isinstance(item.get("file"), str)
        and Path(item["file"]).name == item["file"]
    } if isinstance(monthly_outputs, list) else {}
    months_declared = [month for month in expected if month in monthly_files]
    # Keep manifest-declared months visible for compatibility with pilot panels;
    # separately report whether their Parquet files are physically installed.
    months_available = months_declared
    missing_months = [month for month in expected if month not in months_declared]
    missing_monthly_files = [
        month for month in months_declared
        if not (model_dir / monthly_files[month]).is_file()
    ]
    date_range_complete = start == date(start.year, 1, 1) and end == date(end.year, 12, 31)
    complete = date_range_complete and not missing_months and not missing_monthly_files
    static = {
        "peatland": bool(manifest.get("peat_features_included")),
        "worldcover": bool(manifest.get("worldcover_features_included")),
    }
    return {
        **base,
        "status": "available" if complete else "pilot_available",
        "available": complete,
        "panel_available": True,
        "grid_cells": manifest.get("grid_cells"),
        "date_range": date_range,
        "months_available": months_available,
        "expected_months": len(expected),
        "missing_months": missing_months,
        "missing_monthly_files": missing_monthly_files,
        "date_range_complete": date_range_complete,
        "static_features": static,
        "message": (
            f"The complete daily panel for {start.year}" + (f"–{end.year}" if end.year != start.year else "") + " is installed."
            if complete else
            f"A partial daily panel is installed ({len(months_available)} of {len(expected)} expected months available)."
        ),
    }


@app.get("/api/spatial/grid")
def spatial_grid(
    bbox: str,
    limit: int = 1000,
):
    """Return target-grid polygons intersecting a WGS84 bbox as GeoJSON.

    A bbox is mandatory to prevent accidentally serializing the national grid
    (83k+ polygons) into one response. Geometry is read from the generated
    GeoPackage; this endpoint does not imply daily panel attributes are served.
    """
    from fastapi import HTTPException

    try:
        bounds = tuple(float(value.strip()) for value in bbox.split(","))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="bbox must be min_lon,min_lat,max_lon,max_lat.")
    if len(bounds) != 4:
        raise HTTPException(status_code=422, detail="bbox must contain exactly four coordinates.")
    min_lon, min_lat, max_lon, max_lat = bounds
    if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
        raise HTTPException(status_code=422, detail="bbox coordinates must be valid WGS84 bounds.")
    if not 1 <= limit <= 5000:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 5000.")

    grid_path = SPATIAL_DATA_DIR / "indonesia_grid_5km.gpkg"
    if not grid_path.is_file():
        raise HTTPException(status_code=503, detail="The spatial grid artifact is not installed.")

    try:
        import geopandas as gpd

        frame = gpd.read_file(grid_path, bbox=(min_lon, min_lat, max_lon, max_lat))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read the spatial grid: {exc}")

    if frame.empty:
        return {
            "type": "FeatureCollection",
            "status": "available",
            "crs": "EPSG:4326",
            "bbox": list(bounds),
            "feature_count": 0,
            "truncated": False,
            "features": [],
        }

    if frame.crs is None:
        raise HTTPException(status_code=500, detail="The spatial grid has no CRS.")
    if frame.crs.to_string() != "EPSG:4326":
        frame = frame.to_crs("EPSG:4326")

    expected = [
        "grid_id", "grid_col", "grid_row", "cell_size_m",
        "cell_area_km2", "land_fraction", "centroid_lon", "centroid_lat",
    ]
    properties = [column for column in expected if column in frame.columns]
    frame = frame.sort_values("grid_id").head(limit)
    geojson = json.loads(frame[properties + ["geometry"]].to_json(drop_id=True))
    return {
        "type": "FeatureCollection",
        "status": "available",
        "crs": "EPSG:4326",
        "bbox": list(bounds),
        "feature_count": len(geojson["features"]),
        "truncated": len(geojson["features"]) == limit,
        "limit": limit,
        "features": geojson["features"],
        "semantics": {
            "cell_size_m": "5 km target-grid spacing; not native source resolution",
            "land_fraction": "Fraction of target cell intersecting the Indonesia boundary",
        },
    }


@app.get("/api/spatial/cell/{grid_id}")
def spatial_cell_detail(grid_id: str, date: str | None = None):
    """Return one grid cell's daily feature row from the installed monthly panel."""
    from datetime import date as date_type
    from fastapi import HTTPException

    if not grid_id or len(grid_id) > 64:
        raise HTTPException(status_code=422, detail="grid_id must be a non-empty ID of at most 64 characters.")

    manifest_path = SPATIAL_DATA_DIR / "model_dataset" / "manifest.json"
    if not manifest_path.is_file():
        raise HTTPException(status_code=503, detail="The daily spatial panel is not installed in this API runtime.")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="The daily spatial panel manifest is unreadable.")

    date_range = manifest.get("date_range")
    if not isinstance(date_range, list) or len(date_range) != 2:
        raise HTTPException(status_code=503, detail="The panel manifest has no valid date range.")
    try:
        panel_start = date_type.fromisoformat(date_range[0])
        panel_end = date_type.fromisoformat(date_range[1])
    except (TypeError, ValueError):
        raise HTTPException(status_code=503, detail="The panel manifest has an invalid date range.")
    if panel_start > panel_end:
        raise HTTPException(status_code=503, detail="The panel manifest date range is reversed.")

    if date is None:
        selected_date = panel_end.isoformat()
    else:
        try:
            selected_date = date_type.fromisoformat(date).isoformat()
        except ValueError:
            raise HTTPException(status_code=422, detail="date must use YYYY-MM-DD format.")

    requested_day = date_type.fromisoformat(selected_date)
    if not panel_start <= requested_day <= panel_end:
        raise HTTPException(status_code=404, detail="The requested date is outside the installed panel coverage.")

    monthly_outputs = manifest.get("monthly_outputs")
    if not isinstance(monthly_outputs, list):
        raise HTTPException(status_code=503, detail="The panel manifest has an invalid monthly_outputs list.")
    matching_months = [
        item for item in monthly_outputs
        if isinstance(item, dict) and item.get("month") == selected_date[:7]
    ]
    if len(matching_months) > 1:
        raise HTTPException(status_code=503, detail="The panel manifest contains duplicate entries for the requested month.")
    monthly = matching_months[0] if matching_months else None
    if monthly is None:
        raise HTTPException(status_code=404, detail="The requested date is outside the installed panel coverage.")

    filename = monthly.get("file")
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise HTTPException(status_code=503, detail="The panel manifest contains an invalid monthly filename.")
    panel_path = SPATIAL_DATA_DIR / "model_dataset" / filename
    if not panel_path.is_file():
        raise HTTPException(status_code=503, detail="The monthly spatial panel file listed in the manifest is missing.")

    try:
        import pyarrow.parquet as pq

        table = pq.read_table(
            panel_path,
            filters=[("grid_id", "=", grid_id), ("date", "=", selected_date)],
        )
        rows = table.to_pylist()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read the daily grid panel: {exc}")

    if not rows:
        raise HTTPException(status_code=404, detail="No daily panel row exists for this grid cell and date.")

    return {
        "status": "available",
        "grid_id": grid_id,
        "date": selected_date,
        "record": rows[0],
        "semantics": {
            "firms_hotspot_count": "VIIRS thermal-anomaly detections; zero only when firms_covered is true; not confirmed fires",
            "firms_covered": "Whether FIRMS metadata confirms coverage for this date",
            "t2m_00_utc_c": "2 m air-temperature snapshot at 00:00 UTC (degC)",
            "t2m_12_utc_c": "2 m air-temperature snapshot at 12:00 UTC (degC)",
            "tp_daily_mm": "24-hour precipitation accumulation assigned to this UTC date (mm)",
            "swvl1_00_utc": "Top-layer volumetric soil-water snapshot at 00:00 UTC (m3 m-3)",
            "swvl1_12_utc": "Top-layer volumetric soil-water snapshot at 12:00 UTC (m3 m-3)",
        },
        "source_notes": {
            "era5land": "Values are sampled from mapped native ERA5-Land cells; the 5 km target grid does not increase native source resolution.",
            "peatland": "Harmonized SimU attributes are area-weighted inputs, not per-cell field measurements.",
            "worldcover": "ESA WorldCover 2021 class fractions use approximate sampled pixels; they are static, not daily observations.",
        },
    }


class WhatIfForecastRequest(BaseModel):
    grid_id: str | None = Field(default=None, min_length=1, max_length=64)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    start_date: str
    end_date: str
    temperature_c: float = Field(ge=-20, le=60)
    rainfall_mm: float = Field(ge=0, le=500)


@app.post("/api/forecast/what-if")
def what_if_forecast(request: WhatIfForecastRequest):
    """Compare baseline and one-day environmental perturbation for a single installed grid series."""
    from datetime import date as date_type, timedelta
    from fastapi import HTTPException
    from .manual_crc import forecast_manual_dataset, ManualDatasetError

    try:
        start = date_type.fromisoformat(request.start_date)
        end = date_type.fromisoformat(request.end_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="start_date and end_date must use YYYY-MM-DD.")
    if end < start:
        raise HTTPException(status_code=422, detail="end_date must not be before start_date.")
    day_count = (end - start).days + 1
    if day_count < 30 or day_count > 365:
        raise HTTPException(status_code=422, detail="Select 30–365 consecutive calendar days.")
    resolved_grid_id = request.grid_id.strip() if request.grid_id else None
    if resolved_grid_id is None:
        if request.latitude is None or request.longitude is None:
            raise HTTPException(status_code=422, detail="Provide either grid_id or both latitude and longitude.")
        if not (-11.5 <= request.latitude <= 6.5 and 94 <= request.longitude <= 142):
            raise HTTPException(status_code=422, detail="Coordinates are outside the Indonesia study area.")
        grid_path = SPATIAL_DATA_DIR / "indonesia_grid_5km.gpkg"
        if not grid_path.is_file():
            raise HTTPException(status_code=503, detail="The spatial grid artifact is not installed.")
        try:
            import geopandas as gpd
            from shapely.geometry import Point
            cells = gpd.read_file(grid_path, bbox=(request.longitude - 0.001, request.latitude - 0.001, request.longitude + 0.001, request.latitude + 0.001))
            if cells.empty:
                raise HTTPException(status_code=404, detail="No 5 km grid cell was found near these coordinates.")
            if cells.crs is None:
                raise HTTPException(status_code=503, detail="The spatial grid has no CRS.")
            if cells.crs.to_string() != "EPSG:4326":
                cells = cells.to_crs("EPSG:4326")
            point = Point(request.longitude, request.latitude)
            containing = cells[cells.geometry.intersects(point)]
            if containing.empty:
                raise HTTPException(status_code=404, detail="The coordinates do not fall inside a mapped 5 km land grid cell.")
            if "centroid_lon" in containing.columns and "centroid_lat" in containing.columns:
                containing = containing.assign(_distance=(containing["centroid_lon"] - request.longitude) ** 2 + (containing["centroid_lat"] - request.latitude) ** 2)
                containing = containing.sort_values("_distance")
            resolved_grid_id = str(containing.iloc[0]["grid_id"])
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Could not resolve coordinates to a 5 km grid cell: {exc}")

    model_dir = SPATIAL_DATA_DIR / "model_dataset"
    manifest_path = model_dir / "manifest.json"
    if not manifest_path.is_file():
        raise HTTPException(status_code=503, detail="The installed daily 2026 panel is not available.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        date_range = manifest.get("date_range", [])
        if len(date_range) != 2 or start < date_type.fromisoformat(date_range[0]) or end > date_type.fromisoformat(date_range[1]):
            raise HTTPException(status_code=422, detail="The selected range is outside installed daily-panel coverage.")
        import pyarrow.parquet as pq
        months = manifest.get("monthly_outputs", [])
        month_files = {}
        cursor = start.replace(day=1)
        while cursor <= end:
            matches = [item for item in months if isinstance(item, dict) and item.get("month") == cursor.strftime("%Y-%m")]
            if len(matches) != 1:
                raise HTTPException(status_code=503, detail=f"Daily panel month {cursor:%Y-%m} is missing or ambiguous.")
            filename = matches[0].get("file")
            if not isinstance(filename, str) or Path(filename).name != filename:
                raise HTTPException(status_code=503, detail="The daily-panel manifest contains an invalid filename.")
            month_path = model_dir / filename
            if not month_path.is_file():
                raise HTTPException(status_code=503, detail=f"Daily panel file {filename} is missing.")
            table = pq.read_table(
                month_path,
                filters=[("grid_id", "=", resolved_grid_id), ("date", ">=", start.isoformat()), ("date", "<=", end.isoformat())],
            )
            for row in table.to_pylist():
                month_files[row["date"]] = row
            if cursor.month == 12:
                cursor = cursor.replace(year=cursor.year + 1, month=1)
            else:
                cursor = cursor.replace(month=cursor.month + 1)
    except HTTPException:
        raise
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503, detail=f"Could not validate the installed daily panel: {exc}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read the daily panel for What-if: {exc}")

    expected_dates = [(start + timedelta(days=offset)).isoformat() for offset in range(day_count)]
    missing_dates = [day for day in expected_dates if day not in month_files]
    if missing_dates:
        raise HTTPException(status_code=422, detail=f"Grid series has {len(missing_dates)} missing daily rows; missing dates are not imputed.")
    incomplete_firms = [day for day in expected_dates if month_files[day].get("firms_covered") is not True or month_files[day].get("firms_hotspot_count") is None]
    if incomplete_firms:
        raise HTTPException(status_code=422, detail=f"FIRMS coverage is incomplete on {len(incomplete_firms)} selected day(s); narrow the date range.")
    incomplete_weather = [
        day for day in expected_dates
        if month_files[day].get("t2m_00_utc_c") is None
        or month_files[day].get("t2m_12_utc_c") is None
        or month_files[day].get("tp_daily_mm") is None
    ]
    if incomplete_weather:
        raise HTTPException(status_code=422, detail=f"ERA5-Land temperature or precipitation is missing on {len(incomplete_weather)} selected day(s); narrow the date range.")

    baseline_rows = []
    for day in expected_dates:
        row = month_files[day]
        baseline_rows.append({
            "date": day,
            "hotspot_count": row["firms_hotspot_count"],
            "temperature_c": (float(row["t2m_00_utc_c"]) + float(row["t2m_12_utc_c"])) / 2.0,
            "rainfall_mm": float(row["tp_daily_mm"]),
        })
    scenario_rows = [dict(row) for row in baseline_rows]
    # Perturb only the final observed day's environmental inputs. The CRC recursive
    # forecast then carries these final exogenous values forward as a stated assumption.
    actual_last_temperature = scenario_rows[-1]["temperature_c"]
    actual_last_rainfall = scenario_rows[-1]["rainfall_mm"]
    scenario_rows[-1]["temperature_c"] = request.temperature_c
    scenario_rows[-1]["rainfall_mm"] = request.rainfall_mm
    try:
        baseline = forecast_manual_dataset(baseline_rows, latitude=0.0, longitude=0.0)
        scenario = forecast_manual_dataset(scenario_rows, latitude=0.0, longitude=0.0)
    except ManualDatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail=f"CRC Sparse could not fit this grid series: {exc}")

    baseline_by_horizon = {item["horizon"]: item for item in baseline["predictions"]}
    scenario_by_horizon = {item["horizon"]: item for item in scenario["predictions"]}
    comparison = []
    for horizon in ("T+1", "T+3", "T+7"):
        base_value = baseline_by_horizon[horizon]["hotspot_count_prediction"]
        scenario_value = scenario_by_horizon[horizon]["hotspot_count_prediction"]
        comparison.append({
            "horizon": horizon,
            "target_date": scenario_by_horizon[horizon]["target_date"],
            "baseline_prediction": base_value,
            "scenario_prediction": scenario_value,
            "absolute_change": round(scenario_value - base_value, 4),
        })
    return {
        "status": "research_preview",
        "operational": False,
        "grid_id": resolved_grid_id,
        "centroid_lat": float(month_files[expected_dates[-1]].get("centroid_lat")),
        "centroid_lon": float(month_files[expected_dates[-1]].get("centroid_lon")),
        "date_range": [start.isoformat(), end.isoformat()],
        "training_rows": day_count,
        "scenario_applied_to": "final_observed_day_environmental_inputs_only",
        "actual_final_day_inputs": {"temperature_c": actual_last_temperature, "rainfall_mm": actual_last_rainfall},
        "scenario_final_day_inputs": {"temperature_c": request.temperature_c, "rainfall_mm": request.rainfall_mm},
        "exogenous_assumption": "Final observed-day environmental values are held constant during recursive forecast; this is not a weather forecast.",
        "comparison": comparison,
        "limitations": [
            "Single grid cell only; not a national spatial rerun.",
            "Baseline and scenario are two deterministic CRC Sparse inference runs using the same grid history and frozen configuration; only the final observed-day environmental input differs.",
            "Scenario modifies only the final observed day's temperature and precipitation inputs.",
            "FIRMS values are VIIRS thermal-anomaly detections, not confirmed fires.",
            "This is model sensitivity analysis, not a causal estimate or operational forecast.",
            "Humidity, wind, fuel dryness, and fire-spread dynamics are not included because they are not available as daily inputs in this installed 2026 panel.",
        ],
    }


class WhatIfAdvancedForecastRequest(BaseModel):
    grid_id: str | None = Field(default=None, min_length=1, max_length=64)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    start_date: str
    end_date: str
    temperature_c: float = Field(ge=-20, le=60)
    rainfall_mm: float = Field(ge=0, le=500)
    soil_moisture: float = Field(ge=0, le=1)


@app.post("/api/forecast/what-if-advanced")
def what_if_advanced_forecast(request: WhatIfAdvancedForecastRequest):
    """Compare baseline and one-day environmental perturbation for a single installed grid series."""
    from datetime import date as date_type, timedelta
    from fastapi import HTTPException
    from .manual_crc import forecast_manual_dataset, ManualDatasetError

    try:
        start = date_type.fromisoformat(request.start_date)
        end = date_type.fromisoformat(request.end_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="start_date and end_date must use YYYY-MM-DD.")
    if end < start:
        raise HTTPException(status_code=422, detail="end_date must not be before start_date.")
    day_count = (end - start).days + 1
    if day_count < 30 or day_count > 365:
        raise HTTPException(status_code=422, detail="Select 30–365 consecutive calendar days.")
    resolved_grid_id = request.grid_id.strip() if request.grid_id else None
    if resolved_grid_id is None:
        if request.latitude is None or request.longitude is None:
            raise HTTPException(status_code=422, detail="Provide either grid_id or both latitude and longitude.")
        if not (-11.5 <= request.latitude <= 6.5 and 94 <= request.longitude <= 142):
            raise HTTPException(status_code=422, detail="Coordinates are outside the Indonesia study area.")
        grid_path = SPATIAL_DATA_DIR / "indonesia_grid_5km.gpkg"
        if not grid_path.is_file():
            raise HTTPException(status_code=503, detail="The spatial grid artifact is not installed.")
        try:
            import geopandas as gpd
            from shapely.geometry import Point
            cells = gpd.read_file(grid_path, bbox=(request.longitude - 0.001, request.latitude - 0.001, request.longitude + 0.001, request.latitude + 0.001))
            if cells.empty:
                raise HTTPException(status_code=404, detail="No 5 km grid cell was found near these coordinates.")
            if cells.crs is None:
                raise HTTPException(status_code=503, detail="The spatial grid has no CRS.")
            if cells.crs.to_string() != "EPSG:4326":
                cells = cells.to_crs("EPSG:4326")
            point = Point(request.longitude, request.latitude)
            containing = cells[cells.geometry.intersects(point)]
            if containing.empty:
                raise HTTPException(status_code=404, detail="The coordinates do not fall inside a mapped 5 km land grid cell.")
            if "centroid_lon" in containing.columns and "centroid_lat" in containing.columns:
                containing = containing.assign(_distance=(containing["centroid_lon"] - request.longitude) ** 2 + (containing["centroid_lat"] - request.latitude) ** 2)
                containing = containing.sort_values("_distance")
            resolved_grid_id = str(containing.iloc[0]["grid_id"])
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Could not resolve coordinates to a 5 km grid cell: {exc}")

    model_dir = SPATIAL_DATA_DIR / "model_dataset"
    manifest_path = model_dir / "manifest.json"
    if not manifest_path.is_file():
        raise HTTPException(status_code=503, detail="The installed daily 2026 panel is not available.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        date_range = manifest.get("date_range", [])
        if len(date_range) != 2 or start < date_type.fromisoformat(date_range[0]) or end > date_type.fromisoformat(date_range[1]):
            raise HTTPException(status_code=422, detail="The selected range is outside installed daily-panel coverage.")
        import pyarrow.parquet as pq
        months = manifest.get("monthly_outputs", [])
        month_files = {}
        cursor = start.replace(day=1)
        while cursor <= end:
            matches = [item for item in months if isinstance(item, dict) and item.get("month") == cursor.strftime("%Y-%m")]
            if len(matches) != 1:
                raise HTTPException(status_code=503, detail=f"Daily panel month {cursor:%Y-%m} is missing or ambiguous.")
            filename = matches[0].get("file")
            if not isinstance(filename, str) or Path(filename).name != filename:
                raise HTTPException(status_code=503, detail="The daily-panel manifest contains an invalid filename.")
            month_path = model_dir / filename
            if not month_path.is_file():
                raise HTTPException(status_code=503, detail=f"Daily panel file {filename} is missing.")
            table = pq.read_table(
                month_path,
                filters=[("grid_id", "=", resolved_grid_id), ("date", ">=", start.isoformat()), ("date", "<=", end.isoformat())],
            )
            for row in table.to_pylist():
                month_files[row["date"]] = row
            if cursor.month == 12:
                cursor = cursor.replace(year=cursor.year + 1, month=1)
            else:
                cursor = cursor.replace(month=cursor.month + 1)
    except HTTPException:
        raise
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=503, detail=f"Could not validate the installed daily panel: {exc}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read the daily panel for What-if: {exc}")

    expected_dates = [(start + timedelta(days=offset)).isoformat() for offset in range(day_count)]
    missing_dates = [day for day in expected_dates if day not in month_files]
    if missing_dates:
        raise HTTPException(status_code=422, detail=f"Grid series has {len(missing_dates)} missing daily rows; missing dates are not imputed.")
    incomplete_firms = [day for day in expected_dates if month_files[day].get("firms_covered") is not True or month_files[day].get("firms_hotspot_count") is None]
    if incomplete_firms:
        raise HTTPException(status_code=422, detail=f"FIRMS coverage is incomplete on {len(incomplete_firms)} selected day(s); narrow the date range.")
    incomplete_weather = [
        day for day in expected_dates
        if month_files[day].get("t2m_00_utc_c") is None
        or month_files[day].get("t2m_12_utc_c") is None
        or month_files[day].get("tp_daily_mm") is None
        or month_files[day].get("swvl1_00_utc") is None
        or month_files[day].get("swvl1_12_utc") is None
    ]
    if incomplete_weather:
        raise HTTPException(status_code=422, detail=f"ERA5-Land temperature or precipitation is missing on {len(incomplete_weather)} selected day(s); narrow the date range.")

    baseline_rows = []
    for day in expected_dates:
        row = month_files[day]
        baseline_rows.append({
            "date": day,
            "hotspot_count": row["firms_hotspot_count"],
            "temperature_c": (float(row["t2m_00_utc_c"]) + float(row["t2m_12_utc_c"])) / 2.0,
            "rainfall_mm": float(row["tp_daily_mm"]),
            "soil_moisture": (float(row["swvl1_00_utc"]) + float(row["swvl1_12_utc"])) / 2.0,
        })
    scenario_rows = [dict(row) for row in baseline_rows]
    # Perturb only the final observed day's environmental inputs. The CRC recursive
    # forecast then carries these final exogenous values forward as a stated assumption.
    actual_last_temperature = scenario_rows[-1]["temperature_c"]
    actual_last_rainfall = scenario_rows[-1]["rainfall_mm"]
    actual_last_soil_moisture = scenario_rows[-1]["soil_moisture"]
    scenario_rows[-1]["temperature_c"] = request.temperature_c
    scenario_rows[-1]["rainfall_mm"] = request.rainfall_mm
    scenario_rows[-1]["soil_moisture"] = request.soil_moisture
    try:
        baseline = forecast_manual_dataset(baseline_rows, latitude=0.0, longitude=0.0)
        scenario = forecast_manual_dataset(scenario_rows, latitude=0.0, longitude=0.0)
    except ManualDatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail=f"CRC Sparse could not fit this grid series: {exc}")

    baseline_by_horizon = {item["horizon"]: item for item in baseline["predictions"]}
    scenario_by_horizon = {item["horizon"]: item for item in scenario["predictions"]}
    comparison = []
    for horizon in ("T+1", "T+3", "T+7"):
        base_value = baseline_by_horizon[horizon]["hotspot_count_prediction"]
        scenario_value = scenario_by_horizon[horizon]["hotspot_count_prediction"]
        comparison.append({
            "horizon": horizon,
            "target_date": scenario_by_horizon[horizon]["target_date"],
            "baseline_prediction": base_value,
            "scenario_prediction": scenario_value,
            "absolute_change": round(scenario_value - base_value, 4),
        })
    return {
        "status": "research_preview",
        "operational": False,
        "grid_id": resolved_grid_id,
        "centroid_lat": float(month_files[expected_dates[-1]].get("centroid_lat")),
        "centroid_lon": float(month_files[expected_dates[-1]].get("centroid_lon")),
        "date_range": [start.isoformat(), end.isoformat()],
        "training_rows": day_count,
        "scenario_applied_to": "final_observed_day_environmental_inputs_only",
        "actual_final_day_inputs": {"temperature_c": actual_last_temperature, "rainfall_mm": actual_last_rainfall, "soil_moisture": actual_last_soil_moisture},
        "scenario_final_day_inputs": {"temperature_c": request.temperature_c, "rainfall_mm": request.rainfall_mm, "soil_moisture": request.soil_moisture},
        "exogenous_assumption": "Final observed-day environmental values are held constant during recursive forecast; this is not a weather forecast.",
        "comparison": comparison,
        "limitations": [
            "Single grid cell only; not a national spatial rerun.",
            "Baseline and scenario are two deterministic CRC Sparse inference runs using the same grid history and frozen configuration; only the final observed-day environmental input differs.",
            "Scenario modifies only the final observed day's temperature, precipitation, and top-layer soil-moisture inputs.",
            "FIRMS values are VIIRS thermal-anomaly detections, not confirmed fires.",
            "This is model sensitivity analysis, not a causal estimate or operational forecast.",
            "Humidity, wind, fuel dryness, and fire-spread dynamics are not included because they are not available as daily inputs in this installed 2026 panel.",
        ],
    }


class ManualTemporalRow(BaseModel):
    date: str
    hotspot_count: float
    frp_mean_mw: float | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    wind_speed_ms: float | None = None
    rainfall_mm: float | None = None


class ManualForecastRequest(BaseModel):
    latitude: float = Field(ge=-11, le=6)
    longitude: float = Field(ge=94, le=142)
    rows: list[ManualTemporalRow] = Field(min_length=30, max_length=730)


@app.post("/api/forecast/manual")
def manual_temporal_forecast(request: ManualForecastRequest):
    """Fit CRC Sparse only to one user-supplied daily series; keep all state in memory."""
    from fastapi import HTTPException
    from .manual_crc import forecast_manual_dataset, ManualDatasetError

    try:
        payload = forecast_manual_dataset(
            [row.model_dump() for row in request.rows],
            latitude=request.latitude,
            longitude=request.longitude,
        )
    except ManualDatasetError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=422, detail=f"CRC Sparse could not fit this dataset: {exc}")
    return payload
