import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
boundary = json.loads((root / "geographic/indonesia_admin0.geojson").read_text())
sample = json.loads((root / "raw/era5land_openmeteo_daily_sample.json").read_text())
assert boundary["type"] == "FeatureCollection" and boundary["features"]
assert len(boundary["features"]) == 1
assert len(sample["records"]) == 6
missing={"temperature_2m_mean":0,"precipitation_sum":0}
for item in sample["records"]:
    daily = item["response"]["daily"]
    assert daily["time"] == ["2023-01-01", "2023-01-02", "2023-01-03", "2023-01-04", "2023-01-05"]
    assert len(daily["temperature_2m_mean"]) == len(daily["precipitation_sum"]) == 5
    for key in missing: missing[key] += sum(v is None for v in daily[key])

def bbox(coords, acc):
    if isinstance(coords, (list, tuple)) and len(coords) >= 2 and all(isinstance(v, (int, float)) for v in coords[:2]):
        acc[0] = min(acc[0], coords[0]); acc[1] = min(acc[1], coords[1])
        acc[2] = max(acc[2], coords[0]); acc[3] = max(acc[3], coords[1])
    elif isinstance(coords, (list, tuple)):
        for x in coords: bbox(x, acc)
acc = [float("inf"), float("inf"), float("-inf"), float("-inf")]
for feature in boundary["features"]: bbox(feature["geometry"]["coordinates"], acc)
assert -12 <= acc[1] < -10 and 5 < acc[3] <= 7 and 94 <= acc[0] < 96 and 140 < acc[2] <= 142, acc
manifest_path = root / "manifest.json"
manifest = json.loads(manifest_path.read_text())
manifest["datasets"][0]["sha256"] = hashlib.sha256((root / "geographic/indonesia_admin0.geojson").read_bytes()).hexdigest()
manifest["datasets"][1]["sha256"] = hashlib.sha256((root / "raw/era5land_openmeteo_daily_sample.json").read_bytes()).hexdigest()
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
print("boundary: FeatureCollection, 1 feature, EPSG:4326 per source, bbox", acc)
print("meteorology: 6 point responses x 5 dates; date range 2023-01-01..2023-01-05; null counts", missing)
print("SHA256 boundary", manifest["datasets"][0]["sha256"])
print("SHA256 sample", manifest["datasets"][1]["sha256"])
print("Validation passed")
