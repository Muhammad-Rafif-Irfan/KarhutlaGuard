"""Fetch reproducible sparse Indonesian Open-Meteo daily sample (not national coverage)."""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

points = [(-2, 118), (-1, 104), (-3, 113), (-4, 122), (-8, 115), (0, 132)]
params = {
    "start_date": "2023-01-01", "end_date": "2023-01-05",
    "daily": "temperature_2m_mean,precipitation_sum", "timezone": "UTC",
}
records = []
for lat, lon in points:
    response = requests.get("https://archive-api.open-meteo.com/v1/archive",
                            params={**params, "latitude": lat, "longitude": lon}, timeout=60)
    response.raise_for_status()
    records.append({"requested_latitude": lat, "requested_longitude": lon,
                    "response": response.json()})
    time.sleep(0.2)
out = {"retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
       "source": "Open-Meteo Historical Weather API", "parameters": params,
       "coverage_note": "Six sample points only; not complete Indonesia coverage.",
       "records": records}
Path(__file__).with_name("era5land_openmeteo_daily_sample.json").write_text(
    json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(f"wrote {len(records)} point responses")
