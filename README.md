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

The frontend opens at `http://localhost:5173`; the API is at `http://localhost:8000/api`. The UI currently uses a bundled fixture to keep its presentation available without a running API.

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

The UI's `data/demo/observations.csv` remains hand-authored, synthetic, arbitrary, and without scientific meaning. It is not FIRMS or any other real observation. The map uses an online OpenFreeMap style with a local fallback; its DEMO markers are never presented as observed hotspots. No real observations, validated predictions, model metrics, causal estimates, or operational pipeline are available. Forecast generation remains scheduled-snapshot-only; the API/UI cannot trigger inference. Scenario analysis is unavailable except for explicitly opted-in illustrative API arithmetic, which has no causal or predictive meaning.

## Dataset provenance API

`GET /api/data/sources` exposes the dataset catalog from `data/manifest.json`, including source, product/version, coverage, resolution, acquisition status, record count (when supplied), and caveats. This endpoint is a provenance catalog only: `acquired_limited_sample` does not mean complete model-ready coverage, and an empty discontinued sensor response is not interpreted as zero fire activity. The endpoint does not expose credentials or raw file contents.
