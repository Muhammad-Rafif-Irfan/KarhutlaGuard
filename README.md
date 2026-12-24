# KarhutlaGuard MVP

A local MVP prototype for forest-fire monitoring workflows. It includes an interactive MapLibre map, clearly labeled synthetic demo markers, real Indonesia-area reference datasets, and a CRC Sparse multi-horizon research implementation. It is not an operational fire-monitoring or forecast service.

## Requirements

- Node.js 20+ and npm
- Python 3.10+ and `uv` (for a reproducible local environment)

## Run locally

From the repository root, in two terminals:

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
source .venv/bin/activate
uvicorn backend.app.main:app --reload
```

```bash
npm install
npm run dev
```

The frontend opens at `http://localhost:5173`; the API is at `http://localhost:8000/api`. The About page loads dataset provenance from the API. The Forest Fire Map loads the committed NOAA-20/NOAA-21 FIRMS sample as a separate GeoJSON layer; synthetic demo markers remain independently toggleable. Set `VITE_API_BASE_URL` when the API is hosted somewhere other than `http://localhost:8000`.

## Verify

```bash
source .venv/bin/activate
pytest -q
npm test
npm run build
```

## CRC Sparse prototype

The multi-horizon research implementation lives in `ML/CRC/`. Install its dependencies separately with `uv pip install --python .venv/bin/python -r ML/CRC/requirements.txt`; Parquet input additionally needs `pyarrow`. Run `python -m ML.CRC.inference --help` for the CSV/Parquet CLI. It fits direct T+1/T+3/T+7 readouts, but every horizon remains `pending` and `supported=false` until a chronological holdout evaluation on actual daily grid data is completed. The CRC module is not connected to the API or UI.

## Data and limitations

Real reference artifacts are in `data/`: a geoBoundaries national outline, the Harmonized Indonesia peatland workbook joined by SimU ID to its 5-arcminute spatial grid, and 93 ESA WorldCover 2021 v200 10 m tiles selected by Indonesia's bounding box. WorldCover tiles have not been clipped to the national boundary and include ocean/neighbor pixels. Meteorology is only a five-day Open-Meteo sample at six points, not complete national coverage or a native ERA5-Land download. NASA FIRMS requires a personal MAP_KEY; native ERA5-Land requires a configured CDS account/credential. See `data/README.md` and `data/manifest.json` for provenance, license, coverage, and blockers. Data-validation scripts need the optional package in `data/requirements-validation.txt`.

The UI's `data/demo/observations.csv` remains hand-authored, synthetic, arbitrary, and without scientific meaning. It is not FIRMS or any other real observation. The FIRMS map layer uses two committed five-day sample files (NOAA-20 and NOAA-21, acquisition dates 2026-12-19 through 2026-12-23); it is not live, historical-complete, or nationally temporally complete. Sensor samples are not cross-deduplicated. Every FIRMS point is labeled as a satellite hotspot detection, not a confirmed fire. The map uses an online OpenFreeMap style with a local fallback; DEMO markers are never presented as observed hotspots. No real observations, validated predictions, model metrics, causal estimates, or operational pipeline are available. Forecast generation remains scheduled-snapshot-only; the API/UI cannot trigger inference. Scenario analysis is unavailable except for explicitly opted-in illustrative API arithmetic, which has no causal or predictive meaning.

## FIRMS observation API

`GET /api/observations/firms?start_date=2026-12-19&end_date=2026-12-23&satellite=ALL` returns the acquired NOAA-20/NOAA-21 sample as GeoJSON. `satellite` accepts `ALL`, `NOAA-20`, or `NOAA-21`; dates use `YYYY-MM-DD`. The response includes per-sensor counts, selected filters, and a coverage caveat. Only the dates present in the committed samples are represented; no zero-activity inference is made for missing dates. This is a static acquired sample, not a live FIRMS feed.

## Forecast publication readiness API

`GET /api/forecast/readiness` reports whether a versioned scheduled snapshot is available, the T+1/T+3/T+7 publication states, spatial-validation status, and current blockers. It is a status endpoint only: it does not train a model or trigger inference. Until spatial grid-daily data and chronological spatial holdout review are complete and a scheduled snapshot is published, all horizons remain `pending` and `supported=false`.

## Dataset provenance API

`GET /api/data/sources` exposes the dataset catalog from `data/manifest.json`, including source, product/version, coverage, resolution, acquisition status, record count (when supplied), and caveats. This endpoint is a provenance catalog only: `acquired_limited_sample` does not mean complete model-ready coverage, and an empty discontinued sensor response is not interpreted as zero fire activity. The endpoint does not expose credentials or raw file contents.
