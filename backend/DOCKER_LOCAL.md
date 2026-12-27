# Local Docker API

The optional Docker Compose setup runs the FastAPI backend. The React/Vite frontend runs separately.

## Prepare runtime artifacts

Create the local runtime directory:

```bash
mkdir -p runtime/spatial
```

Download/extract the required spatial and forecast runtime artifacts into this directory. The directory should contain:

```text
runtime/spatial/
├── indonesia_grid_5km.gpkg
├── forecasts/
│   └── latest.json
└── model_dataset/
    └── manifest.json
```

Do not commit downloaded/generated runtime artifacts. Set `KARHUTLAGUARD_SPATIAL_HOST_DIR` in a local `.env` file if the artifact directory is elsewhere:

```dotenv
KARHUTLAGUARD_SPATIAL_HOST_DIR=/absolute/path/to/runtime
```

## Start the API

```bash
docker compose build api
docker compose up -d api
docker compose logs -f api
```

The API listens on `http://localhost:8000`. The runtime directory is mounted read-only inside the container.

## Verify

```bash
curl http://localhost:8000/api/health
curl http://localhost:8000/api/spatial/readiness
curl http://localhost:8000/api/forecast/readiness
curl "http://localhost:8000/api/forecast/grid?bbox=94,-11,142,6&horizon=T%2B1&limit=5000"
```

A healthy process does not imply that data artifacts are installed. Check readiness responses before interpreting map or forecast availability.

## Boundaries

- The Docker image contains application code and small fixtures, not the multi-gigabyte source datasets or generated runtime artifacts.
- Forecast snapshots are precomputed offline; API requests do not train a model or trigger inference.
- Forecast output remains a research preview, not an operational fire forecast.
- FIRMS records are satellite thermal-anomaly detections, not confirmed fires.
- Missing cells/dates remain unknown, not zero.
