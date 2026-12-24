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
    assert payload["generation_mode"] == "scheduled_snapshot_only"
    assert payload["latest_snapshot"] is None
    assert payload["spatial_validation_complete"] is False
    assert [item["horizon"] for item in payload["horizons"]] == ["T+1", "T+3", "T+7"]
    assert all(item["supported"] is False and item["snapshot_available"] is False for item in payload["horizons"])
    assert any("national aggregate" in blocker for blocker in payload["blockers"])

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
    assert payload["map_layer_available"] is False
