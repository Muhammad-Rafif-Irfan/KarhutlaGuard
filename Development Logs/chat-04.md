# chat-04 — Bounded FIRMS and ERA5-Land credential probes

**Date:** 2026-12-23 (UTC; exact request times are recorded in `data/manifest.json`)

## Goal

Use the user-provided source credentials only for narrow validation requests, without retaining them in project files or logs.

## Changes

- Added `data/processed/fetch_firms_recent.py` and `fetch_era5land_probe.py`. Both accept credentials through environment variables; the CDS fetcher uses a temporary private HOME and removes its credential file after the request.
- Added `data/processed/validate_ingestion_probes.py`, `data/requirements-fetch.txt`, and expanded `data/requirements-validation.txt` for NetCDF inspection.
- Retrieved one FIRMS VIIRS SNPP NRT rolling five-day Indonesia-bounding-box response. It contains only the CSV header: 0 detections, 122 bytes. It is not evidence of no fires.
- Retrieved one native ERA5-Land day probe for 2024-01-01 at 00:00 and 12:00 UTC, for 2 m temperature, total precipitation, and layer-1 volumetric soil water over `[6,95,-12,142]`. NetCDF size: 389,507 bytes; grid dimensions 2 × 181 × 471.
- Updated `data/README.md` and `data/manifest.json` with bounded scope, timestamps, exact request parameters, counts, variable names, caveats, and SHA-256 checksums. No credential value was written into the repository.

## Decisions

- Do not expand into historical FIRMS products, extra sensors, or a full-year ERA5-Land request in this step.
- Treat the empty FIRMS CSV as an empty returned sample, not as zero observed activity.
- Keep the Open-Meteo six-point sample distinct from native ERA5-Land.
- Keep prediction/training claims blocked: these artifacts do not constitute complete daily grid data.

## Tests

All data validators passed on 2026-12-23 UTC:

- `validate_sources.py`: boundary FeatureCollection 1 feature and Open-Meteo sample 6×5 dates validated; both source hashes matched.
- `validate_peat.py`: 26,883 polygons; workbook sheet checks passed; 303,276 serialized data cells, zero blank serialized cells.
- `validate_worldcover.py`: 93 tiles, 1,371,142,478 bytes; sampled raster metadata passed.
- `verify_manifest.py`: 7 datasets; WorldCover inventory and hashes passed; Zenodo container CRC checks passed.
- `validate_ingestion_probes.py`: FIRMS header-only 0-row file and ERA5-Land dimensions/variables/non-null counts and checksums passed.

## Issues

- FIRMS returned no rows for the rolling five-day request.
- Full temporal coverage for FIRMS and ERA5-Land remains outstanding.
- ERA5-Land probe is bbox-wide, not clipped to the administrative polygon.

## Next steps

1. Keep the current probe artifacts and provenance; do not infer missing days or fill absent observations with zero.
2. A separate explicit data-acquisition step is needed for broader temporal coverage and complete source validation before grid aggregation/model evaluation.
