# Installing runtime artifacts

The current Render API reads pre-published runtime artifacts. It does not train CRC Sparse or run inference during API requests.

## Runtime contents

The installer places these files under `KARHUTLAGUARD_SPATIAL_DATA_DIR`:

- `indonesia_grid_5km.gpkg` — Indonesia target-grid geometry.
- `forecasts/latest.json` — versioned CRC Sparse forecast snapshot.
- `model_dataset/` — compact daily panel for forecast-covered grids.

The 2026 forecast is a research preview, not an operational forecast. Cells absent from the snapshot are unknown, not zero.

## Publish the runtime artifacts

Use the manual GitHub Actions workflow [Publish 2026 runtime artifacts](https://github.com/Muhammad-Rafif-Irfan/KarhutlaGuard/actions/workflows/publish-2026-runtime-artifacts.yml) on `feature/spatial-grid-5km`.

The workflow takes successful source run IDs for:
- `karhutlaguard-spatial-dataset-2026`
- `karhutlaguard-forecast-2026`

It validates the forecast snapshot, compacts the daily panel for forecast-covered grids, and publishes the grid, forecast, and panel artifacts. The workflow's default run IDs are examples from the current research run; replace them when newer successful source runs are used.

## Install on a backend host

Install backend dependencies and provide a GitHub token with Actions artifact read access:

```bash
python -m pip install -r backend/requirements.txt
export KARHUTLAGUARD_GITHUB_TOKEN=YOUR_GITHUB_TOKEN
```

Then install artifacts from the same publisher workflow run:

```bash
python backend/scripts/install_forecast_artifacts.py \
  --spatial-run-id PUBLISHER_RUN_ID \
  --forecast-run-id PUBLISHER_RUN_ID \
  --output-dir /var/data/karhutlaguard-2026
```

Set:

```text
KARHUTLAGUARD_SPATIAL_DATA_DIR=/var/data/karhutlaguard-2026
```

Verify the runtime after restarting the API:

```bash
curl http://localhost:8000/api/health
curl http://localhost:8000/api/spatial/readiness
curl http://localhost:8000/api/forecast/readiness
curl "http://localhost:8000/api/forecast/grid?bbox=94,-11,142,6&horizon=T%2B1&limit=5000"
```

## Render

The repository's `render.yaml` deploys the API from `feature/spatial-grid-5km`. The Docker image includes `backend/start_render.sh`, which invokes the installer when the required runtime files are missing.

Configure `KARHUTLAGUARD_GITHUB_TOKEN` as a secret in Render. The Blueprint also configures:
- `KARHUTLAGUARD_SPATIAL_DATA_DIR`
- `KARHUTLAGUARD_SPATIAL_RUN_ID`
- `KARHUTLAGUARD_FORECAST_RUN_ID`
- `KARHUTLAGUARD_CORS_ORIGINS`

The two run-ID variables must identify the publisher workflow run that contains the published runtime artifacts. Keep the token out of Git and logs. See [Deployment](../docs/DEPLOYMENT.md) for frontend/API deployment boundaries and readiness checks.

Render Free storage is ephemeral. The startup script re-downloads missing artifacts after a restart or spin-up; this is suitable for an MVP preview, not durable production hosting.
