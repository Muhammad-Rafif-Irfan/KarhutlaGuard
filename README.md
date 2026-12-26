<p align="center">
  <img src="public/karhutlaguard-banner.svg" alt="KarhutlaGuard — Forest Fire Monitoring and Spatial Forecasting" width="100%">
</p>

<p align="center">
  <strong>Indonesia-focused forest-fire monitoring and spatial forecasting research preview</strong>
</p>

<p align="center">
  <a href="docs/PROJECT_STATUS.md">Project status</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a> ·
  <a href="docs/DEPLOYMENT.md">Deployment</a> ·
  <a href="data/README.md">Data provenance</a>
</p>

> [!WARNING]
> **Research preview — not an operational fire-monitoring or emergency-response system.** FIRMS records are satellite thermal-anomaly detections, not confirmed fires. Forecast outputs are precomputed research estimates and must not be used for emergency response.

## Overview

KarhutlaGuard brings together satellite thermal-anomaly observations, environmental and geographic context, a 5 km target analysis grid, and **Classical Reservoir Computing (CRC) Sparse** research forecasts for Indonesia.

The application separates five kinds of information so they are not confused:
- **FIRMS detections** — observed satellite thermal anomalies.
- **National forecast** — predictions from a published CRC Sparse research snapshot.
- **Uploaded CSV forecast** — results generated from a user's uploaded input.
- **User-entered locations** — temporary points for What-if scenarios.
- **Demo data** — synthetic examples, explicitly labelled as illustrative.

## Application structure

The application is split into the user-facing web client, API, data preparation pipeline, and offline model workflow.

```mermaid
flowchart TB
    subgraph UI["Frontend · React + TypeScript + Vite"]
      LAND["Landing"]
      MAP["Forest Fire Map"]
      FC["Forecasting"]
      INS["Forecast Insights / What-if"]
      ABOUT["About"]
    end

    subgraph API["Backend · FastAPI"]
      OBS["FIRMS observations"]
      GRID["5 km spatial grid & cell details"]
      READY["Forecast readiness"]
      PRED["Published forecast grid"]
      UPLOAD["Manual CSV / scenario endpoints"]
    end

    subgraph DATA["Data preparation"]
      RAW["FIRMS · ERA5-Land · geographic inputs"]
      PRE["Spatial preprocessing & grid aggregation"]
      PANEL["Grid-daily feature panel"]
      RAW --> PRE --> PANEL
    end

    subgraph MODEL["Offline research workflow"]
      ADAPTER["CRC spatial dataset adapter"]
      RES["Sparse recurrent reservoir"]
      READOUT["Ridge readouts · T+1 / T+3 / T+7"]
      SNAP["Versioned forecast snapshot"]
      PANEL --> ADAPTER --> RES --> READOUT --> SNAP
    end

    LAND --> API
    MAP --> OBS
    MAP --> GRID
    FC --> READY
    FC --> PRED
    INS --> UPLOAD
    SNAP --> PRED
    PANEL --> GRID
```

**Runtime boundary:** model fitting, holdout evaluation, and forecast generation happen offline in the research workflow. The API serves the published spatial and forecast artifacts; an API request does not train the model or trigger fresh inference.

For a deeper component breakdown, see [Architecture](docs/ARCHITECTURE.md).

## CRC Sparse: how forecasting works

KarhutlaGuard uses a **sparse Classical Reservoir Computing (CRC)** model. Reservoir computing maps a time sequence into a higher-dimensional dynamic state using a recurrent network whose internal weights are fixed after initialization. A lightweight readout is trained to predict the target.

### Model flow

```mermaid
flowchart LR
    A["Daily inputs per grid cell<br/>FIRMS count + environmental features"] --> B["Preprocessing<br/>log1p selected variables<br/>train-only min-max scaling"]
    B --> C["Sparse recurrent reservoir<br/>fixed input & recurrent weights"]
    C --> D["State update<br/>tanh + leak rate"]
    D --> E["Concatenate input and reservoir state"]
    E --> F["Ridge readout"]
    F --> G1["T+1"]
    F --> G3["T+3"]
    F --> G7["T+7"]
```

### Main stages

1. **Prepare daily sequences.** Each spatial grid cell has a time-ordered series with a hotspot-count target and available numeric environmental features. Only eligible consecutive segments are retained; missing observations are not silently filled with zero.
2. **Transform and scale inputs.** Hotspot counts and rainfall/precipitation/runoff variables receive `log1p`. Min-max bounds are fitted on chronological training rows only, then applied to later rows.
3. **Build the sparse reservoir.** A seeded random recurrent matrix is sparsified using a configured connection density and scaled to a target spectral radius. Input weights and recurrent weights remain fixed during readout fitting.
4. **Update reservoir state.** At each time step, the previous input, previous reservoir state, and bias pass through a `tanh` activation. A leak-rate update controls how much of the candidate state replaces the previous state.
5. **Train direct readouts.** The input features and reservoir state are concatenated. Separate Ridge readouts are fitted for T+1, T+3, and T+7 targets. These are direct horizon predictions, not recursive rollouts.
6. **Evaluate chronologically.** Holdout target dates must occur after the global training cutoff. CRC metrics are compared with a persistence baseline that carries forward the origin-day hotspot count.

### What “Sparse” means

The recurrent reservoir does not use a fully connected internal matrix. Only a configured fraction of recurrent connections is retained (the tuned benchmark configuration currently uses density 0.03). This reduces the number of active recurrent weights while preserving a nonlinear state representation. Reservoir weights are fixed; the Ridge readout is the trainable part of this pipeline.

### Current research status and limitations

- The published 2026 output is a **precomputed `research_preview` snapshot**, not live inference.
- Forecast horizons are T+1, T+3, and T+7.
- The snapshot is marked `operational=false` and `supported=false`; passing tests or obtaining retrospective metrics does not establish operational forecast skill.
- The current 2026 experiment uses a bounded, nationally distributed candidate sample and only cells with sufficient contiguous, complete source data.
- The 2026 standalone experiment is not merged with the 2024–2025 baseline and does not establish multi-year generalization.
- FIRMS targets are thermal-anomaly counts, not verified fire labels.
- A 5 km target grid is a spatial aggregation/indexing framework; it does not increase the native resolution of ERA5-Land or other input products.
- Missing cells and dates mean unknown coverage, not zero activity.

Implementation details, parameters, and experiment instructions are maintained in [ML/CRC/README.md](ML/CRC/README.md).

## Product areas

| Area | Purpose |
|---|---|
| Landing | Project overview and research context |
| Forest Fire Map | FIRMS detections, spatial grid context, and map layers |
| Forecasting | National CRC Sparse snapshot, horizons, and uploaded CSV workflow |
| Forecast Insights | Analysis and What-if scenarios |
| About | Model, data provenance, and limitations |

## Tech stack

- **Frontend:** React, TypeScript, Vite, MapLibre GL, Recharts.
- **Backend:** Python, FastAPI.
- **Forecasting:** NumPy, pandas, scikit-learn, sparse reservoir features, Ridge readouts.
- **Data:** FIRMS VIIRS, ERA5-Land, geographic and land-cover reference inputs.
- **Automation:** GitHub Actions.
- **Deployment:** Docker and Render for the API; static hosting for the frontend.

## Run locally

Requirements: Node.js 20+, npm, and Python 3.11 recommended. Docker is optional.

### 1. Start the API

From the repository root:

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
source .venv/bin/activate
uvicorn backend.app.main:app --reload
```

API: `http://localhost:8000`.

### 2. Start the frontend

In another terminal:

```bash
npm ci
npm run dev
```

Frontend: `http://localhost:5173`. Set `VITE_API_BASE_URL` at build time when the API is hosted elsewhere.

Some map and forecast features require runtime artifacts in the API environment. Check readiness endpoints rather than interpreting missing artifacts as zero activity.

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

## Research workflows

- `ML/CRC/` — CRC Sparse implementation, spatial dataset preparation, inference, evaluation, and benchmark scripts.
- `ML/Benchmark/` — comparative CRC Sparse, RNN, and LSTM benchmarks.
- `data/processed/` — source acquisition, 5 km grid creation, FIRMS aggregation, ERA5-Land features, and panel assembly.
- `.github/workflows/` — tests, spatial-data pipelines, 2026 extension, forecast evaluation, and runtime artifact publishing.

See [Deployment and workflows](docs/DEPLOYMENT.md) and [Spatial preprocessing](data/processed/SPATIAL_PREPROCESSING.md) before running data or model jobs.

## API endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Process health |
| `GET /api/data/sources` | Dataset provenance catalog |
| `GET /api/observations/firms` | FIRMS observations and filters |
| `GET /api/spatial/readiness` | Spatial artifact availability |
| `GET /api/spatial/grid` | Viewport-filtered 5 km grid |
| `GET /api/spatial/cell/{grid_id}` | Selected grid-cell daily details |
| `GET /api/forecast/readiness` | Forecast snapshot and validation status |
| `GET /api/forecast/grid` | Viewport/horizon-filtered forecast |

## Documentation

- [Project status](docs/PROJECT_STATUS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Deployment and GitHub Actions](docs/DEPLOYMENT.md)
- [Development history](docs/DEVELOPMENT_HISTORY.md)
- [Data sources and provenance](data/README.md)
- [CRC Sparse methodology](ML/CRC/README.md)

## Branch

Active work for the spatial-grid release is maintained on `feature/spatial-grid-5km`. This documentation update does not merge the branch into `main`.
