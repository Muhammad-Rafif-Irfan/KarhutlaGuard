# KarhutlaGuard

KarhutlaGuard is an Indonesia-focused forest-fire monitoring and forecasting **MVP/research preview**. It combines satellite thermal-anomaly detections, a 5 km spatial analysis grid, environmental/geographic context, and CRC Sparse research outputs.

> **Important:** KarhutlaGuard is not an operational fire-monitoring or emergency-response system. FIRMS detections are satellite thermal anomalies, not confirmed fires. Forecast outputs are research previews, not operational predictions.

## Product areas

- **Landing** — project overview and research context.
- **Forest Fire Map** — MapLibre map for FIRMS detections, spatial-grid context, and separately identified map layers.
- **Forecasting** — national CRC Sparse forecast snapshot, forecast horizons, and uploaded CSV workflow.
- **Forecast Insights** — analysis and What-if interface; user-entered locations and manual inputs remain distinct from national forecast data.
- **About** — project, data provenance, model, and limitations.

Observed detections, national forecast predictions, uploaded-CSV results, user-entered locations, and synthetic demo markers are separate data categories. Their legends and colors must not be conflated.

## Current status

The published 2026 CRC Sparse snapshot has been reported as `research_preview`, with origin date `2026-12-17`, 1,200 grid cells, and 3,600 predictions. It is precomputed and non-operational. Check `GET /api/forecast/readiness` for the live runtime status; do not assume that a successful API health check means a forecast artifact is installed.

See [Project status](docs/PROJECT_STATUS.md) for current capabilities, boundaries, and items not yet claimed.

## Architecture

- Frontend: React 19, TypeScript, Vite, MapLibre GL, and Recharts.
- Backend: FastAPI.
- Research: Python CRC Sparse implementation and model benchmarks.
- Data: reproducible spatial preprocessing, source manifests, and grid-level artifacts.
- CI/research workflows: GitHub Actions.
- API deployment: Render Blueprint and Docker.

See [Architecture](docs/ARCHITECTURE.md) for component responsibilities and data flow.

## Requirements

- Node.js 20+ and npm.
- Python 3.11 recommended.
- Docker is optional for local API container testing.

## Run locally

### 1. Start the API

From the repository root:

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
source .venv/bin/activate
uvicorn backend.app.main:app --reload
```

API base URL: `http://localhost:8000`.

### 2. Start the frontend

In a second terminal:

```bash
npm ci
npm run dev
```

Frontend URL: `http://localhost:5173`. Set `VITE_API_BASE_URL` at build time if the API is not at `http://localhost:8000`.

Some map and forecast features require runtime artifacts to be installed in the API environment. Their absence is reported by readiness endpoints; the app should not treat missing artifacts as zero activity.

## Verify

```bash
source .venv/bin/activate
python -m pytest backend/tests ML/CRC/tests data/processed/tests -q
npm test
npm run build
```

The optional benchmark suite has separate dependencies:

```bash
uv pip install --python .venv/bin/python -r ML/Benchmark/requirements.txt
.venv/bin/python -m pytest ML/Benchmark/tests -q
```

Spatial data validation may require the optional packages in `data/requirements-validation.txt`.

## Research workflows

- `ML/CRC/`: CRC Sparse model, preprocessing, spatial dataset adapter, inference, evaluation, and forecast generation.
- `ML/Benchmark/`: CRC Sparse vs LSTM vs RNN benchmark implementation.
- `data/processed/`: source acquisition, 5 km grid generation, FIRMS aggregation, ERA5-Land mapping/features, static covariates, and panel assembly.
- `.github/workflows/`: automated tests, data pipelines, 2026 extension, forecast evaluation, and runtime artifact publishing.

See [Deployment and workflows](docs/DEPLOYMENT.md), [Spatial preprocessing](data/processed/SPATIAL_PREPROCESSING.md), and the relevant ML README files before running research jobs.

## Data and scientific limitations

- FIRMS VIIRS records are thermal-anomaly detections, not confirmed fires.
- NOAA-20/NOAA-21 samples are separate sensor records; cross-sensor deduplication is not assumed.
- The target grid is 5 km for spatial indexing/aggregation. ERA5-Land and other input products retain their native source resolution and provenance.
- Missing observations, uncovered dates, and absent forecast cells are unknown, not zero.
- The 2026 forecast is a versioned, offline-generated research snapshot. The API does not train models or trigger inference.
- Synthetic fixtures are illustrative only and are not observations.
- WorldCover is a static 2021 covariate; peatland attributes are harmonized source inputs, not 5 km field measurements.
- No operational fire-confirmation, emergency-response, causal, or validated real-time forecast claim is made.

Full source provenance, licenses, acquisition status, coverage, and caveats are recorded in [data/README.md](data/README.md) and [data/manifest.json](data/manifest.json).

## API endpoints

- `GET /api/health` — process health.
- `GET /api/data/sources` — dataset provenance catalog.
- `GET /api/observations/firms` — FIRMS observations with date/satellite filters.
- `GET /api/spatial/readiness` — spatial artifact availability.
- `GET /api/spatial/grid` — viewport-filtered 5 km grid GeoJSON.
- `GET /api/spatial/cell/{grid_id}` — selected grid-cell daily details.
- `GET /api/forecast/readiness` — forecast snapshot and validation status.
- `GET /api/forecast/grid` — viewport/horizon-filtered forecast GeoJSON.

Use the readiness endpoints before interpreting map or forecast availability. See [Deployment](docs/DEPLOYMENT.md) for runtime setup and verification.

## Repository guide

| Path | Contents |
|---|---|
| `src/` | Frontend application and tests |
| `backend/` | FastAPI application, runtime scripts, and tests |
| `ML/CRC/` | CRC Sparse research implementation |
| `ML/Benchmark/` | Comparative model benchmarks |
| `data/` | Source data, provenance, preprocessing, and tests |
| `.github/workflows/` | CI and research/data workflows |
| `docs/` | Current status, architecture, deployment, and consolidated history |
| `Development Logs/` | Historical product-area implementation notes |

## Branch policy

Active development and deployment configuration for this work live on `feature/spatial-grid-5km`. This cleanup does not merge or retarget the branch.
