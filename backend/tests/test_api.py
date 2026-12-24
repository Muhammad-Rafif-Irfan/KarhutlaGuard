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
