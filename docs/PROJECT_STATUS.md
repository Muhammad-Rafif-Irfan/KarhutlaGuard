# Project status

Last reviewed: 2026-12-26  
Working branch: `feature/spatial-grid-5km`

## Product scope

KarhutlaGuard is an MVP/research preview for exploring satellite thermal-anomaly detections, spatial context, and CRC Sparse forecast outputs in Indonesia. It is not an operational fire detection, fire confirmation, emergency-response, or decision-support service.

## Current capabilities

- React + TypeScript + Vite frontend with Landing, Forest Fire Map, Forecasting, Forecast Insights, and About areas.
- MapLibre map with FIRMS VIIRS detections, 5 km spatial-grid support, map filters, and clearly separated forecast/demo layers.
- FastAPI backend exposing health, observation, spatial-data, forecast-readiness, forecast-grid, and data-provenance endpoints.
- CRC Sparse spatial research pipeline and a separately generated 2026 research-preview snapshot.
- Manual CSV forecast upload and user-entered what-if locations are separate from the national forecast layer.
- GitHub Actions pipelines for spatial preprocessing, 2026 extension data, CRC evaluation, tests, and runtime artifact publishing.
- Render Blueprint for the API; frontend hosting is configured separately.

## Runtime snapshot

The deployed 2026 snapshot has been reported as `research_preview`, with `forecast_available=true`, `operational=false`, origin date `2026-12-17`, 1,200 grid cells, and 3,600 predictions. This is a precomputed snapshot, not live inference. Recheck `GET /api/forecast/readiness` for the current runtime state.

## Scientific and data boundaries

- FIRMS points are satellite thermal-anomaly detections, not confirmed fires.
- A missing grid/date or absent forecast cell is unknown, not zero.
- The 5 km target grid is a spatial aggregation/indexing framework; it does not make ERA5-Land or other source products natively 5 km.
- Forecast snapshots are generated offline. API requests do not train CRC or trigger new inference.
- A research-preview snapshot is not an operational forecast and must not be used for emergency response.
- Synthetic demo fixtures are illustrative only and must never be mixed with observed or predicted data without explicit provenance labels.

## Not yet claimed

- Live FIRMS streaming or complete national real-time coverage.
- Validated operational forecast skill or causal/explainability claims.
- A continuously retrained model or inference-on-demand API.
- Complete and homogeneous coverage for every input feature, grid cell, and date.

## Current source of truth

Use this status page for the current product state. Detailed data provenance belongs in `data/README.md` and `data/manifest.json`; API/runtime setup belongs in `docs/DEPLOYMENT.md` and `backend/SPATIAL_RUNTIME_INSTALL.md`. Older implementation notes in `Development Logs/` are historical snapshots and may describe earlier states.
