# Local Docker Runtime

This optional Docker setup runs the existing FastAPI application. The React/Vite frontend remains a separate development or Vercel deployment, consistent with the project architecture.

## 1. Prepare the spatial artifact directory

Create the host directory before starting Compose:

```bash
mkdir -p runtime/spatial
```

Download and extract the `karhutlaguard-spatial-dataset-4` artifact from the successful Spatial Data Build workflow into this directory. Keep the extracted GeoPackage and `model_dataset/` directory together. Do not commit the extracted dataset to Git.

If you extracted the artifact elsewhere, create a root `.env` file:

```dotenv
KARHUTLAGUARD_SPATIAL_HOST_DIR=/absolute/path/to/extracted/artifact
```

The mounted directory is read-only inside the API container. The API does not copy or modify the source artifact.

## 2. Validate the extracted artifact

Run the existing validator before starting the API:

```bash
python backend/scripts/validate_spatial_runtime.py --source runtime/spatial
```

If using another location, replace the source path accordingly. Fix any validation errors before treating the spatial panel as available.

## 3. Build and start the API

```bash
docker compose build api
docker compose up -d api
docker compose logs -f api
```

The API listens on `http://localhost:8000`.

## 4. Verify runtime endpoints

```bash
curl http://localhost:8000/api/health
curl http://localhost:8000/api/spatial/readiness
curl "http://localhost:8000/api/spatial/grid?bbox=100.35,-0.65,101.65,0.75&limit=1000"
```

Select a real `grid_id` from the GeoJSON response and query its daily panel:

```bash
curl "http://localhost:8000/api/spatial/cell/GRID_ID?date=2025-12-30"
```

A healthy API process does not mean the spatial artifact is installed. The readiness endpoint must report `available: true` before the complete 2024–2025 panel is considered available.

## Runtime boundaries

- The image contains the API code and small demo/provenance fixtures, not the multi-gigabyte spatial artifact.
- The spatial artifact is mounted from the host through a persistent directory.
- Forecast snapshots are generated offline and mounted with the spatial artifact; API requests never train a model.
- Generated outputs are research previews only, not operational or independently approved forecasts.
- This Compose configuration is for local development and validation; it does not select or configure a production hosting provider.

## 5. Generate the CRC Sparse map-preview snapshot

After the artifact is installed, generate a bounded regional snapshot from the repository root. Example bounds around the Pekanbaru/Riau area:

```bash
python -m ML.CRC.generate_spatial_forecast \
  --spatial-data-dir runtime/spatial \
  --bbox 100.2 -0.7 102.0 1.5 \
  --max-grids 150
```

The full 2024–2025 spatial-data workflow now runs this generator automatically after assembling the panel and includes `forecasts/latest.json` in the same downloadable dataset artifact. The command below is retained for regenerating the snapshot locally. It selects eligible grid cells with complete contiguous history, fits the frozen CRC Sparse horizon configurations, evaluates a chronological holdout against persistence, and writes:

`runtime/spatial/forecasts/latest.json`

Install the generator dependencies first with `pip install -r ML/CRC/requirements.txt`, then run it from the repository root. It does not modify the source panel or commit generated forecasts. The mounted API reads the snapshot on the next request; no container rebuild is needed.

Open the Forest Fire Map page, zoom to the selected area, then enable **Forecast overlay** and choose T+1, T+3, or T+7. The Forecasting page shows snapshot coverage and retrospective holdout metrics.

The snapshot is explicitly labeled **research preview / not operational**. The current source panel ends on 2025-12-31, so this is a historical research preview until newer FIRMS and ERA5-Land inputs are acquired and processed. It covers only the selected bbox and eligible cells; cells without a prediction are unknown, not zero. FIRMS targets are satellite thermal-anomaly detections, not confirmed fires. Do not use the preview for emergency response or operational decisions.
