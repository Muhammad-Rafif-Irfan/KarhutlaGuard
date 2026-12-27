#!/bin/sh
set -eu

DATA_DIR="${KARHUTLAGUARD_SPATIAL_DATA_DIR:-/var/data/karhutlaguard-2026}"
SPATIAL_RUN_ID="${KARHUTLAGUARD_SPATIAL_RUN_ID:-51867072935}"
FORECAST_RUN_ID="${KARHUTLAGUARD_FORECAST_RUN_ID:-51867072935}"
APP_PORT="${PORT:-10000}"
export KARHUTLAGUARD_SPATIAL_DATA_DIR="$DATA_DIR"

echo "[KarhutlaGuard] Startup script entered."
echo "[KarhutlaGuard] Runtime data directory: $DATA_DIR"
echo "[KarhutlaGuard] Render port: $APP_PORT"

if [ ! -s "$DATA_DIR/indonesia_grid_5km.gpkg" ] || [ ! -s "$DATA_DIR/forecasts/latest.json" ] || [ ! -s "$DATA_DIR/model_dataset/manifest.json" ]; then
  if [ -z "${KARHUTLAGUARD_GITHUB_TOKEN:-}" ]; then
    echo "[KarhutlaGuard] KARHUTLAGUARD_GITHUB_TOKEN is required to install the 2026 runtime artifacts." >&2
    exit 1
  fi
  echo "[KarhutlaGuard] Installing published 2026 grid, forecast, and daily-panel artifacts into $DATA_DIR"
  python /app/backend/scripts/install_forecast_artifacts.py \
    --spatial-run-id "$SPATIAL_RUN_ID" \
    --forecast-run-id "$FORECAST_RUN_ID" \
    --output-dir "$DATA_DIR"
else
  echo "[KarhutlaGuard] Runtime grid, forecast, and daily panel already exist; skipping artifact download."
fi

echo "[KarhutlaGuard] Checking that the FastAPI application can be imported..."
python -c 'import app.main; print("[KarhutlaGuard] FastAPI import succeeded.", flush=True)'

echo "[KarhutlaGuard] Starting Uvicorn on 0.0.0.0:$APP_PORT"
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "$APP_PORT"
