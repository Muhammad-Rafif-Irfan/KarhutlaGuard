from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_and_status_are_explicit_about_demo_mode():
    assert client.get("/api/health").json() == {"status": "ok"}
    status = client.get("/api/status").json()
    assert status["mode"] == "synthetic_demo"
    assert status["operational"] is False


def test_observations_are_typed_synthetic_fixture_records():
    payload = client.get("/api/observations").json()
    assert payload["type"] == "synthetic_demo"
    assert payload["status"] == "demo_only"
    assert payload["records"]
    assert all(record["type"] == "synthetic_demo" for record in payload["records"])
    assert all(record["status"] != "observed" for record in payload["records"])


def test_all_forecast_horizons_are_pending_and_latest_is_unavailable():
    horizons = client.get("/api/forecast/horizons").json()
    assert [item["horizon"] for item in horizons["items"]] == ["T+1", "T+3", "T+7"]
    assert all(item["status"] == "pending" and item["supported"] is False for item in horizons["items"])
    latest = client.get("/api/forecast/latest").json()
    assert latest["type"] == "predicted"
    assert latest["status"] == "unavailable"
    assert latest["records"] == []


def test_scenario_is_unavailable_without_explicit_toy_demo_mode():
    unavailable = client.post("/api/scenario", json={"rainfall_change_pct": -20}).json()
    assert unavailable["status"] == "unavailable"
    toy = client.post("/api/scenario", json={"rainfall_change_pct": -20, "illustrative_toy_demo": True}).json()
    assert toy["status"] == "illustrative"
    assert toy["type"] == "simulated"
    assert "hypothetical" in toy["disclaimer"].lower()



def test_data_sources_expose_manifest_provenance_and_limitations():
    payload = client.get("/api/data/sources").json()
    assert payload["status"] == "catalog_available"
    assert payload["provenance_file"] == "data/manifest.json"
    names = {item["name"]: item for item in payload["sources"]}
    assert names
    noaa20 = next(item for name, item in names.items() if "NOAA-20" in name)
    assert noaa20["status"] == "acquired_limited_sample"
    assert noaa20["record_count"] == 660
    snpp = next(item for name, item in names.items() if "SNPP" in name)
    assert snpp["status"] == "discontinued_source_empty_sample"
    assert "not evidence of zero fire activity" in snpp["caveats"]
    assert all(item.get("caveats") is not None for item in payload["sources"])



def test_local_frontend_origin_can_read_api():
    response = client.options(
        "/api/data/sources",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_firms_geojson_exposes_only_labeled_acquired_hotspot_detections():
    response = client.get("/api/observations/firms")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "acquired_limited_sample"
    assert payload["record_type"] == "satellite_hotspot_detection"
    assert payload["is_confirmed_fire"] is False
    assert payload["feature_count"] == len(payload["features"])
    assert payload["sensors"] == {"NOAA-20": 660, "NOAA-21": 709}
    assert all(feature["geometry"]["type"] == "Point" for feature in payload["features"])
    assert all(feature["properties"]["record_type"] == "satellite_hotspot_detection" for feature in payload["features"])


def test_firms_geojson_filters_date_and_sensor():
    response = client.get(
        "/api/observations/firms",
        params={"start_date": "2026-12-19", "end_date": "2026-12-19", "satellite": "NOAA-20"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["sensors"]["NOAA-20"] > 0
    assert payload["sensors"].get("NOAA-21", 0) == 0
    assert all(feature["properties"]["satellite"] == "NOAA-20" for feature in payload["features"])
    assert all(feature["properties"]["acq_date"] == "2026-12-19" for feature in payload["features"])


def test_firms_geojson_rejects_invalid_date_range():
    response = client.get(
        "/api/observations/firms",
        params={"start_date": "2026-12-23", "end_date": "2026-12-19"},
    )
    assert response.status_code == 422


def test_forecast_readiness_is_explicitly_unavailable_until_spatial_snapshot_review():
    response = client.get("/api/forecast/readiness")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "pending"
    assert payload["forecast_available"] is False
    assert payload["generation_mode"] == "national_spatially_stratified_preview"
    assert payload["latest_snapshot"] is None
    assert payload["spatial_validation_complete"] is False
    assert [item["horizon"] for item in payload["horizons"]] == ["T+1", "T+3", "T+7"]
    assert all(item["supported"] is False and item["snapshot_available"] is False for item in payload["horizons"])

    assert any("snapshot" in blocker.lower() for blocker in payload["blockers"])


def test_forecast_readiness_exposes_generated_snapshot_as_non_operational_preview(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    forecast_dir = tmp_path / "forecasts"
    forecast_dir.mkdir()
    snapshot = {
        "schema_version": 1,
        "snapshot_id": "demo-snapshot",
        "created_at": "2026-12-25T00:00:00+00:00",
        "model_version": "crc-sparse-spatial-preview-v1",
        "horizons": ["T+1", "T+3", "T+7"],
        "generation_mode": "manual_bounded_snapshot",
        "origin_date": "2025-12-30",
        "grid_count": 2,
        "prediction_count": 6,
        "predictions": [
            {"grid_id": grid, "horizon": horizon}
            for grid in ("g1", "g2") for horizon in ("T+1", "T+3", "T+7")
        ],
        "evaluation": [],
        "limitations": ["Research preview only."],
    }
    (forecast_dir / "latest.json").write_text(json.dumps(snapshot), encoding="utf-8")

    response = client.get("/api/forecast/readiness")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "research_preview"
    assert payload["forecast_available"] is True
    assert payload["operational"] is False
    assert payload["spatial_validation_complete"] is False
    assert payload["latest_snapshot"]["id"] == "demo-snapshot"
    assert all(item["supported"] and item["snapshot_available"] for item in payload["horizons"])
    assert "not an operational" in payload["message"].lower()


def test_forecast_grid_rejects_invalid_bbox_before_snapshot_lookup():
    response = client.get("/api/forecast/grid", params={"bbox": "101,1,100,2"})
    assert response.status_code == 422

def test_firms_insights_aggregate_only_acquired_records_without_filling_missing_dates():
    response = client.get("/api/insights/firms")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "descriptive_acquired_sample"
    assert payload["is_confirmed_fire"] is False
    assert payload["total_detections"] == 1369
    assert payload["dates_with_records"] == sorted(payload["dates_with_records"])
    assert sum(item["detections"] for item in payload["daily"]) == 1369
    assert all(item["detections"] == item["noaa20"] + item["noaa21"] for item in payload["daily"])
    assert set(payload["daynight"]) == {"D", "N", "unknown"}
    assert "not zero activity" in payload["coverage_note"]


def test_firms_insights_can_filter_to_one_sensor_and_day():
    response = client.get(
        "/api/insights/firms",
        params={"start_date": "2026-12-19", "end_date": "2026-12-19", "satellite": "NOAA-20"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total_detections"] == sum(item["detections"] for item in payload["daily"])
    assert all(item["noaa21"] == 0 for item in payload["daily"])
    assert all(item["noaa20"] == item["detections"] for item in payload["daily"])


def test_spatial_readiness_is_explicit_when_ci_artifact_is_not_installed(monkeypatch, tmp_path):
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    response = client.get("/api/spatial/readiness")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "artifact_not_installed"
    assert payload["available"] is False
    assert payload["grid_available"] is False
    assert payload["panel_available"] is False
    assert payload["map_layer_available"] is False
    assert "not installed" in payload["message"].lower()


def test_spatial_readiness_marks_one_month_panel_as_pilot(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (tmp_path / "indonesia_grid_5km.gpkg").write_bytes(b"test-grid-placeholder")
    (model_dir / "manifest.json").write_text(json.dumps({
        "grid_cells": 83694,
        "date_range": ["2024-01-01", "2024-01-31"],
        "monthly_outputs": [{"month": "2024-01", "file": "karhutlaguard_grid_daily_2024-01.parquet"}],
        "peat_features_included": True,
        "worldcover_features_included": True,
    }), encoding="utf-8")

    payload = client.get("/api/spatial/readiness").json()
    assert payload["status"] == "pilot_available"
    assert payload["available"] is False
    assert payload["grid_cells"] == 83694
    assert payload["months_available"] == ["2024-01"]
    assert payload["missing_months"][0] == "2024-02"
    assert payload["date_range_complete"] is False
    assert payload["map_layer_available"] is True


def test_spatial_readiness_requires_all_monthly_files_not_only_manifest_entries(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (tmp_path / "indonesia_grid_5km.gpkg").write_bytes(b"test-grid-placeholder")
    monthly_outputs = []
    for year in (2024, 2025):
        for month in range(1, 13):
            month_key = f"{year}-{month:02d}"
            filename = f"karhutlaguard_grid_daily_{month_key}.parquet"
            monthly_outputs.append({"month": month_key, "file": filename})
            if month_key != "2025-12":
                (model_dir / filename).write_bytes(b"test-parquet-placeholder")
    (model_dir / "manifest.json").write_text(json.dumps({
        "grid_cells": 83694,
        "date_range": ["2024-01-01", "2025-12-31"],
        "monthly_outputs": monthly_outputs,
        "peat_features_included": True,
        "worldcover_features_included": True,
    }), encoding="utf-8")

    payload = client.get("/api/spatial/readiness").json()
    assert payload["status"] == "pilot_available"
    assert payload["available"] is False
    assert payload["missing_months"] == []
    assert payload["missing_monthly_files"] == ["2025-12"]
    assert payload["date_range_complete"] is True


def test_spatial_readiness_accepts_complete_2024_2025_panel(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (tmp_path / "indonesia_grid_5km.gpkg").write_bytes(b"test-grid-placeholder")
    monthly_outputs = []
    for year in (2024, 2025):
        for month in range(1, 13):
            month_key = f"{year}-{month:02d}"
            filename = f"karhutlaguard_grid_daily_{month_key}.parquet"
            monthly_outputs.append({"month": month_key, "file": filename})
            (model_dir / filename).write_bytes(b"test-parquet-placeholder")
    (model_dir / "manifest.json").write_text(json.dumps({
        "grid_cells": 83694,
        "date_range": ["2024-01-01", "2025-12-31"],
        "monthly_outputs": monthly_outputs,
        "peat_features_included": True,
        "worldcover_features_included": True,
    }), encoding="utf-8")

    payload = client.get("/api/spatial/readiness").json()
    assert payload["status"] == "available"
    assert payload["available"] is True
    assert payload["months_available"] == [item["month"] for item in monthly_outputs]
    assert payload["missing_months"] == []
    assert payload["missing_monthly_files"] == []
    assert payload["date_range_complete"] is True


def test_spatial_grid_endpoint_returns_bbox_limited_geojson(monkeypatch, tmp_path):
    import geopandas as gpd
    from shapely.geometry import box
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    grid = gpd.GeoDataFrame(
        {
            "grid_id": ["g5k_1_1", "g5k_1_2"],
            "grid_col": [1, 1],
            "grid_row": [1, 2],
            "cell_size_m": [5000.0, 5000.0],
            "cell_area_km2": [25.0, 25.0],
            "land_fraction": [1.0, 0.8],
            "centroid_lon": [101.0, 101.0],
            "centroid_lat": [0.0, 1.0],
        },
        geometry=[box(100.9, -0.1, 101.1, 0.1), box(100.9, 0.9, 101.1, 1.1)],
        crs="EPSG:4326",
    )
    grid.to_file(tmp_path / "indonesia_grid_5km.gpkg", layer="grid", driver="GPKG")

    response = client.get("/api/spatial/grid", params={"bbox": "100.8,-0.2,101.2,0.2"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "FeatureCollection"
    assert payload["crs"] == "EPSG:4326"
    assert payload["feature_count"] == 1
    assert payload["features"][0]["properties"]["grid_id"] == "g5k_1_1"
    assert payload["features"][0]["geometry"]["type"] == "Polygon"
    assert payload["truncated"] is False


def test_spatial_grid_endpoint_validates_bbox_and_limit():
    assert client.get("/api/spatial/grid", params={"bbox": "101,0,100,1"}).status_code == 422
    assert client.get("/api/spatial/grid", params={"bbox": "100,0,102,1", "limit": 6000}).status_code == 422


def test_spatial_cell_detail_returns_daily_panel_row(monkeypatch, tmp_path):
    import json
    import pandas as pd
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (model_dir / "manifest.json").write_text(json.dumps({
        "date_range": ["2024-01-01", "2024-01-31"],
        "monthly_outputs": [{"month": "2024-01", "file": "karhutlaguard_grid_daily_2024-01.parquet"}],
    }), encoding="utf-8")
    pd.DataFrame([{
        "grid_id": "g5k_1_2",
        "date": "2024-01-31",
        "firms_hotspot_count": 0,
        "firms_covered": True,
        "t2m_00_utc_c": 25.5,
        "tp_daily_mm": 12.0,
        "peat_fraction": 0.4,
    }]).to_parquet(model_dir / "karhutlaguard_grid_daily_2024-01.parquet", index=False)

    response = client.get("/api/spatial/cell/g5k_1_2")
    assert response.status_code == 200
    payload = response.json()
    assert payload["date"] == "2024-01-31"
    assert payload["record"]["firms_hotspot_count"] == 0
    assert payload["record"]["firms_covered"] is True
    assert payload["record"]["t2m_00_utc_c"] == 25.5
    assert payload["record"]["peat_fraction"] == 0.4


def test_spatial_cell_detail_preserves_missing_firms_coverage(monkeypatch, tmp_path):
    import json
    import pandas as pd
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (model_dir / "manifest.json").write_text(json.dumps({
        "date_range": ["2024-01-01", "2024-01-31"],
        "monthly_outputs": [{"month": "2024-01", "file": "karhutlaguard_grid_daily_2024-01.parquet"}],
    }), encoding="utf-8")
    pd.DataFrame([{
        "grid_id": "g5k_1_2",
        "date": "2024-01-31",
        "firms_hotspot_count": pd.NA,
        "firms_covered": False,
        "t2m_00_utc_c": None,
    }]).to_parquet(model_dir / "karhutlaguard_grid_daily_2024-01.parquet", index=False)

    response = client.get("/api/spatial/cell/g5k_1_2", params={"date": "2024-01-31"})
    assert response.status_code == 200
    record = response.json()["record"]
    assert record["firms_hotspot_count"] is None
    assert record["firms_covered"] is False
    assert record["t2m_00_utc_c"] is None


def test_spatial_cell_detail_validates_date_and_panel_coverage(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (model_dir / "manifest.json").write_text(json.dumps({
        "date_range": ["2024-01-01", "2024-01-31"],
        "monthly_outputs": [{"month": "2024-01", "file": "karhutlaguard_grid_daily_2024-01.parquet"}],
    }), encoding="utf-8")

    assert client.get("/api/spatial/cell/g5k_1_2", params={"date": "bad-date"}).status_code == 422
    assert client.get("/api/spatial/cell/g5k_1_2", params={"date": "2024-02-01"}).status_code == 404


def test_spatial_cell_detail_rejects_dates_outside_manifest_range(monkeypatch, tmp_path):
    import json
    import pandas as pd
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (model_dir / "manifest.json").write_text(json.dumps({
        "date_range": ["2024-01-15", "2024-01-31"],
        "monthly_outputs": [{"month": "2024-01", "file": "karhutlaguard_grid_daily_2024-01.parquet"}],
    }), encoding="utf-8")
    pd.DataFrame([{
        "grid_id": "g5k_1_2",
        "date": "2024-01-01",
        "firms_hotspot_count": 2,
        "firms_covered": True,
    }]).to_parquet(model_dir / "karhutlaguard_grid_daily_2024-01.parquet", index=False)

    response = client.get(
        "/api/spatial/cell/g5k_1_2",
        params={"date": "2024-01-01"},
    )
    assert response.status_code == 404
    assert "outside" in response.json()["detail"].lower()


def test_spatial_cell_detail_rejects_malformed_monthly_outputs_manifest(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    (model_dir / "manifest.json").write_text(json.dumps({
        "date_range": ["2024-01-01", "2024-01-31"],
        "monthly_outputs": None,
    }), encoding="utf-8")

    response = client.get(
        "/api/spatial/cell/g5k_1_2",
        params={"date": "2024-01-31"},
    )
    assert response.status_code == 503
    assert "monthly_outputs" in response.json()["detail"]


def test_spatial_cell_detail_rejects_duplicate_month_manifest_entries(monkeypatch, tmp_path):
    import json
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    model_dir = tmp_path / "model_dataset"
    model_dir.mkdir()
    entry = {"month": "2024-01", "file": "karhutlaguard_grid_daily_2024-01.parquet"}
    (model_dir / "manifest.json").write_text(json.dumps({
        "date_range": ["2024-01-01", "2024-01-31"],
        "monthly_outputs": [entry, entry],
    }), encoding="utf-8")

    response = client.get(
        "/api/spatial/cell/g5k_1_2",
        params={"date": "2024-01-31"},
    )
    assert response.status_code == 503
    assert "duplicate" in response.json()["detail"].lower()


def test_spatial_readiness_reports_grid_layer_without_daily_panel(monkeypatch, tmp_path):
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    (tmp_path / "indonesia_grid_5km.gpkg").write_bytes(b"grid-placeholder")
    payload = client.get("/api/spatial/readiness").json()
    assert payload["grid_available"] is True
    assert payload["panel_available"] is False
    assert payload["map_layer_available"] is True


def test_forecast_grid_joins_snapshot_records_to_target_cell_geometry(monkeypatch, tmp_path):
    import json
    import geopandas as gpd
    from shapely.geometry import box
    import app.main as api

    monkeypatch.setattr(api, "SPATIAL_DATA_DIR", tmp_path)
    forecast_dir = tmp_path / "forecasts"
    forecast_dir.mkdir()
    (forecast_dir / "latest.json").write_text(json.dumps({
        "schema_version": 1,
        "snapshot_id": "map-preview",
        "created_at": "2026-12-25T00:00:00+00:00",
        "model_version": "crc-sparse-spatial-preview-v1",
        "horizons": ["T+1"],
        "predictions": [{
            "grid_id": "g1", "horizon": "T+1", "origin_date": "2025-12-30",
            "target_date": "2025-12-31", "hotspot_count_prediction": 2.5,
        }],
    }), encoding="utf-8")
    grid_path = tmp_path / "indonesia_grid_5km.gpkg"
    grid_path.touch()
    grid = gpd.GeoDataFrame(
        {"grid_id": ["g1"], "grid_col": [1], "grid_row": [2]},
        geometry=[box(100.0, 0.0, 100.05, 0.05)], crs="EPSG:4326",
    )
    monkeypatch.setattr(gpd, "read_file", lambda *args, **kwargs: grid)

    response = client.get("/api/forecast/grid", params={
        "bbox": "99.9,-0.1,100.1,0.1", "horizon": "T+1",
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "research_preview"
    assert payload["operational"] is False
    assert payload["feature_count"] == 1
    feature = payload["features"][0]
    assert feature["properties"]["grid_id"] == "g1"
    assert feature["properties"]["hotspot_count_prediction"] == 2.5
    assert feature["geometry"]["type"] == "Point"
    assert [round(value, 6) for value in feature["geometry"]["coordinates"]] == [100.025, 0.025]
