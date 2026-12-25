#!/bin/sh
set -eu

DATA_DIR="${KARHUTLAGUARD_SPATIAL_DATA_DIR:-/var/data/karhutlaguard-2026}"
SPATIAL_RUN_ID="${KARHUTLAGUARD_SPATIAL_RUN_ID:-51867072935}"
FORECAST_RUN_ID="${KARHUTLAGUARD_FORECAST_RUN_ID:-51867072935}"
export KARHUTLAGUARD_SPATIAL_DATA_DIR="$DATA_DIR"

if [ ! -s "$DATA_DIR/indonesia_grid_5km.gpkg" ] || [ ! -s "$DATA_DIR/forecasts/latest.json" ]; then
  if [ -z "${KARHUTLAGUARD_GITHUB_TOKEN:-}" ]; then
    echo "KARHUTLAGUARD_GITHUB_TOKEN is required to install the 2026 runtime artifacts." >&2
    exit 1
  fi
  echo "Installing published 2026 forecast artifacts into $DATA_DIR"
  python /app/backend/scripts/install_forecast_artifacts.py \
    --spatial-run-id "$SPATIAL_RUN_ID" \
    --forecast-run-id "$FORECAST_RUN_ID" \
    --output-dir "$DATA_DIR"
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
