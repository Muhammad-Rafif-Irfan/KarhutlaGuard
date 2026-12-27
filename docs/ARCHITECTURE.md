# Architecture

## High-level layout

```text
React + TypeScript + Vite
  └── MapLibre / Recharts
        │ HTTP (VITE_API_BASE_URL)
        ▼
FastAPI (backend/app)
  ├── observations and data provenance
  ├── spatial grid and selected-cell details
  ├── forecast readiness and precomputed forecast grid
  └── manual CRC CSV workflow

Research and data pipelines
  ├── data/processed       spatial preprocessing and feature assembly
  ├── ML/CRC               CRC Sparse model, adapter, and forecast generation
  ├── ML/Benchmark         model-capacity research benchmark
  └── .github/workflows    CI, preprocessing, evaluation, artifact publishing
```

## Main directories

| Path | Responsibility |
|---|---|
| `src/` | Frontend pages, map workspaces, components, styles, and frontend tests |
| `backend/app/` | FastAPI application and API routes |
| `backend/scripts/` | Runtime artifact installation, compaction, and validation |
| `backend/tests/` | API and runtime-validator tests |
| `ML/CRC/` | CRC Sparse implementation, preprocessing, spatial adapter, inference, evaluation, and tests |
| `ML/Benchmark/` | CRC Sparse vs LSTM vs RNN benchmark implementation |
| `data/processed/` | Reproducible data acquisition, spatial preprocessing, builders, validators, and tests |
| `data/raw/` | Acquired source snapshots and inputs used by preprocessing |
| `data/geographic/` | National boundary and SimU reference geometry |
| `data/demo/` | Explicitly synthetic demo fixture |
| `.github/workflows/` | Automated tests and research/data workflows |
| `docs/` | Current architecture, status, deployment, and consolidated history |

## Data flow

1. Source files and geographic references are acquired with provenance recorded in `data/manifest.json`.
2. Preprocessing scripts build the Indonesia 5 km target grid and grid-level source features.
3. The CRC spatial adapter selects eligible grid/date sequences without converting uncovered or missing values into zero.
4. Forecast generation runs offline in GitHub Actions and publishes a versioned snapshot artifact.
5. The backend installs/reads published runtime artifacts and exposes read-only endpoints.
6. The frontend renders observed detections, national forecast predictions, uploaded-CSV results, and user-entered locations as separate layers.

## Layer semantics

- **FIRMS detections:** observed satellite thermal-anomaly detections.
- **National forecast:** model-generated predicted hotspot activity from a published snapshot.
- **Uploaded CSV forecast:** results from the user's uploaded input workflow.
- **User-entered locations:** temporary manual scenario locations.
- **DEMO:** synthetic illustrative markers only.

Do not reuse a layer's legend color or label for another semantic category. The legend must match the actual MapLibre layer paint properties.

## Key contracts

- Coordinates exchanged with MapLibre and GeoJSON use WGS84 longitude/latitude (EPSG:4326).
- The target analysis grid is 5 km and uses stable grid IDs.
- Forecast horizons are T+1, T+3, and T+7.
- The 2026 snapshot is a research preview and is not operational.
- Missingness and source coverage must be preserved; absent records are not automatically zero.
