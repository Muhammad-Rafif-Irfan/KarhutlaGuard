# Deployment and local development

## Local development

Requirements: Node.js 20+ with npm, Python 3.11 recommended, and Docker only if using the optional container workflow.

### API

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
source .venv/bin/activate
uvicorn backend.app.main:app --reload
```

API base URL: `http://localhost:8000`.

### Frontend

In a second terminal:

```bash
npm ci
npm run dev
```

Frontend URL: `http://localhost:5173`. If the API is hosted elsewhere, set `VITE_API_BASE_URL` to its base URL before building.

## Verification

```bash
source .venv/bin/activate
python -m pytest backend/tests ML/CRC/tests data/processed/tests -q
npm test
npm run build
```

The benchmark suite under `ML/Benchmark/tests` has its own optional ML dependencies; install `ML/Benchmark/requirements.txt` before running it.

## Render API deployment

The root `render.yaml` Blueprint deploys the API from `feature/spatial-grid-5km` using the root `Dockerfile`. The container startup script is `backend/start_render.sh`.

Required secret:
- `KARHUTLAGUARD_GITHUB_TOKEN`: a GitHub token that can read this repository's Actions artifacts.

Runtime configuration in `render.yaml`:
- `KARHUTLAGUARD_SPATIAL_DATA_DIR`: runtime artifact directory.
- `KARHUTLAGUARD_SPATIAL_RUN_ID`: publisher workflow run containing the grid artifact.
- `KARHUTLAGUARD_FORECAST_RUN_ID`: publisher workflow run containing the forecast artifact.
- `KARHUTLAGUARD_CORS_ORIGINS`: allowed frontend origins; replace wildcard with the deployed frontend origin before public production use.

At startup, the container installs the grid, forecast snapshot, and compact daily panel if the required runtime files are missing, then starts Uvicorn. The runtime snapshot is static; no model training or inference is triggered by an API request.

Health/readiness checks:
```bash
curl https://YOUR-API.onrender.com/api/health
curl https://YOUR-API.onrender.com/api/spatial/readiness
curl https://YOUR-API.onrender.com/api/forecast/readiness
```

Render Free services have ephemeral storage and may spin down. The startup script therefore downloads runtime artifacts again when files are missing. This is an MVP deployment arrangement, not durable production storage.

## Frontend deployment

Deploy the Vite app as a static site separately. Set the build-time variable `VITE_API_BASE_URL` to the API URL. Configure the API's CORS allowlist to the exact frontend origin.

## GitHub Actions workflows

| Workflow | Purpose |
|---|---|
| `crc-spatial-tests.yml` | Backend, CRC, frontend build, spatial preprocessing tests, and Docker build |
| `spatial-data-build.yml` | Spatial grid, FIRMS aggregation, ERA5-Land features, and assembled data artifacts |
| `spatial-data-2026-extension.yml` | Standalone 2026 spatial data extension |
| `spatial-forecast-2026.yml` | CRC Sparse evaluation and 2026 research-preview snapshot |
| `publish-2026-runtime-artifacts.yml` | Publishes compact runtime grid, forecast, and daily-panel artifacts |
| `spatial-data-audit.yml` | Audits a completed spatial dataset artifact |
| `crc-research-benchmarks.yml` | Manually runs CRC research tuning and aggregate benchmarks |

Do not delete or rename workflow files without checking their workflow dispatch links, artifact names, run-ID inputs, and Render startup configuration.
