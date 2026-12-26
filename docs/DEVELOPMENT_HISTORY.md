# Consolidated development history

This file is the consolidated historical record of the project. The former `Development Logs/` folder contained superseded product-area notes and has been retired. This history is not the current product specification; for current capabilities and limitations, see [Project status](PROJECT_STATUS.md).

## 2026-12-23 — MVP foundation, data provenance, and map

- Established the React/TypeScript/Vite frontend, FastAPI backend, four dashboard areas, test suites, and local run instructions.
- Added MapLibre with an OpenFreeMap basemap, demo markers, map controls, and explicit provenance labels.
- Acquired reference boundary, SimU peatland, WorldCover, Open-Meteo sample, FIRMS probes, and one bounded native ERA5-Land probe.
- Recorded licenses, coverage, acquisition state, caveats, and hashes in `data/manifest.json`.
- Kept synthetic demo observations separate from satellite detections. FIRMS thermal anomalies were not described as confirmed fires.
- Added the initial CRC Sparse multi-horizon prototype; horizons remained pending until evaluated on suitable data.

## 2026-12-24 — CRC benchmarking and historical acquisition pipeline

- Added the CRC Sparse vs LSTM vs RNN research benchmark and unit tests.
- Added FIRMS NOAA-20 historical acquisition, ERA5-Land monthly acquisition, and a national daily dataset builder for the 2024–2025 period.
- Preserved missing coverage rather than imputing uncovered dates as zero.
- Kept credentials in environment variables and out of repository files.
- Benchmark outputs were not committed as measured results unless produced by an actual experiment.

## 2026-12-25 — Spatial grid and 2026 research pipeline

- Added the Indonesia 5 km target grid, FIRMS grid aggregation, ERA5-Land grid mapping/daily features, and spatial-panel builders.
- Added spatial readiness, viewport grid, and selected-cell API/UI support.
- Added a standalone 2026 extension pipeline and CRC Sparse forecast evaluation workflow.
- Published the 2026 forecast as a precomputed research preview. Its missing cells remain unknown, and the snapshot is not operational.
- Added a runtime artifact publisher/installer so the API can read a compact grid, forecast snapshot, and daily panel without committing generated runtime artifacts.

## 2026-12-26 — Runtime, deployment, and interface maintenance

- The API deployment uses the Render Blueprint, Dockerfile, and `backend/start_render.sh`.
- The runtime installer reads published GitHub Actions artifacts; the API serves snapshots rather than training or running inference on demand.
- Frontend map legends and What-if panel layout received maintenance fixes.
- Work remains on `feature/spatial-grid-5km`; this history does not authorize merging the branch.

## Persistent engineering decisions

1. Keep observed detections, predicted values, synthetic demo data, uploaded-CSV results, and user-entered locations separate.
2. Preserve source provenance, license, resolution, time coverage, and missingness.
3. Do not interpret a missing row or uncovered period as zero activity.
4. Keep forecast claims bounded to the exact snapshot and evaluation protocol.
5. Do not call a research preview operational.
6. Do not commit secrets, temporary credentials, local environments, or generated multi-gigabyte runtime artifacts.
