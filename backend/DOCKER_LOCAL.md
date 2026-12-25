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
- The API continues to expose forecasts as unavailable until the separate spatial validation and forecast publication gates are completed.
- No prediction API contract is introduced by this Docker setup.
- This Compose configuration is for local development and validation; it does not select or configure a production hosting provider.
