# Installing the spatial runtime artifact

The current spatial API reads only two parts of the generated artifact:

- `indonesia_grid_5km.gpkg` for map geometry.
- `model_dataset/` (manifest plus 24 monthly Parquet files) for selected-cell daily details.

The full research artifact also contains large intermediate ERA5-Land and static-feature files. Those intermediates are not needed by the current read-only API endpoints, so the runtime path can point directly at the extracted artifact directory without copying the data into the Git repository.

## 1. Download and extract

Download `karhutlaguard-spatial-dataset-4` from the [Spatial data pipeline #4](https://github.com/Muhammad-Rafif-Irfan/KarhutlaGuard/actions/runs/51713240939), then extract it to a persistent volume or disk attached to the backend runtime.

For example:

```bash
mkdir -p /mnt/karhutlaguard-spatial
unzip karhutlaguard-spatial-dataset-4.zip -d /mnt/karhutlaguard-spatial
```

The artifact upload strips the common `data/processed` path prefix, so the extracted directory should contain `indonesia_grid_5km.gpkg` and `model_dataset/manifest.json` at its root. The validator also accepts a nested `data/processed` directory.

The artifact is about 6.95 GB before extraction. Ensure the persistent volume has enough free space for the extracted GeoPackage and all monthly Parquet files. Do not commit these generated files to Git.

## 2. Validate the extracted artifact

From the repository root:

```bash
python backend/scripts/validate_spatial_runtime.py \
  --source /mnt/karhutlaguard-spatial
```

The validator checks the exact 2024-01-01 through 2025-12-31 date range, all 24 monthly manifest entries, the existence of every monthly Parquet file, the GeoPackage, and both static feature flags. It exits non-zero if any required component is absent or unsafe.

## 3. Configure the backend runtime

Set this environment variable in the backend service:

```text
KARHUTLAGUARD_SPATIAL_DATA_DIR=/mnt/karhutlaguard-spatial
```

The volume must be persistent and mounted at the same path whenever the service starts. The backend already includes GeoPandas and PyArrow in `backend/requirements.txt`.

Then restart the API and verify:

```bash
curl http://localhost:8000/api/spatial/readiness
curl "http://localhost:8000/api/spatial/grid?bbox=100.35,-0.65,101.65,0.75&limit=1000"
```

For one returned `grid_id`, test its daily record:

```bash
curl "http://localhost:8000/api/spatial/cell/GRID_ID?date=2025-12-30"
```

The grid endpoint requires a WGS84 bounding box and limits responses to 5,000 features. The cell endpoint returns one grid/date record; it does not return a fire-confirmation label.

## Data-quality caveats

- ERA5-Land precipitation for 2025-12-31 remains missing because the 2026-01 source month is not yet in the acquired archive; the feature builder intentionally does not impute it.
- FIRMS counts are VIIRS thermal-anomaly detections, not confirmed fires. Zero is meaningful only on dates marked covered by FIRMS metadata.
- ERA5-Land values are mapped from native source cells. The 5 km target grid does not create 5 km meteorological observations.
- Peatland attributes are area-weighted harmonized SimU inputs; WorldCover fractions are sampled static 2021 covariates.

## Deployment note

No hosting provider or persistent-volume configuration is defined in this repository at this stage. The commands above prepare and validate the runtime data directory, but the hosting service still needs a persistent disk/volume mounted at the configured path. A GitHub Actions artifact is not automatically mounted into a deployed API container.

## Standalone 2026 forecast preview

The 2026 workflow produces a separate forecast artifact. It is not automatically mounted into the API. To serve the 2026 map preview, the API runtime needs only:

- `indonesia_grid_5km.gpkg` from `karhutlaguard-spatial-dataset-2026`.
- `forecasts/latest.json` from `karhutlaguard-forecast-2026`.

The monthly Parquet panels and ERA5-Land intermediates are not required by the current forecast map endpoint. Keep the forecast snapshot and GeoPackage together under one runtime directory:

```text
/mnt/karhutlaguard-2026/
├── indonesia_grid_5km.gpkg
└── forecasts/
    └── latest.json
```

Download both artifacts from their respective successful Actions runs. Extract the spatial dataset artifact and copy its root-level `indonesia_grid_5km.gpkg` into the directory above. Extract the forecast artifact to a temporary directory, then copy its root-level `latest.json` into `/mnt/karhutlaguard-2026/forecasts/latest.json`.

Configure the backend service:

```text
KARHUTLAGUARD_SPATIAL_DATA_DIR=/mnt/karhutlaguard-2026
```

After restarting the API, the following endpoints should report the installed preview and serve its map points:

```bash
curl http://localhost:8000/api/forecast/readiness
curl "http://localhost:8000/api/forecast/grid?bbox=94,-11,142,6&horizon=T%2B1&limit=5000"
```

This installs a static, precomputed research snapshot only. The API does not train the model or generate new forecasts. Replace `latest.json` only when a newer research run is intentionally published. The 2026 snapshot ends at origin date 2026-12-17, and it remains non-operational; grid cells absent from the snapshot are unknown, not zero.

## One-command installation of the standalone 2026 forecast

The `Spatial forecast 2026 (standalone)` workflow now publishes a second, lightweight artifact named `karhutlaguard-grid-2026`, containing only the GeoPackage needed to draw the map. This avoids downloading the 933 MB source artifact to the API host. The workflow downloads the existing spatial artifact inside GitHub Actions and republishes only the grid; it does not rebuild ERA5-Land or FIRMS data.

First, rerun the manual `Spatial forecast 2026 (standalone)` workflow from the `main` branch. Keep `source_run_id` set to `51827078143` unless you intentionally select a newer successful spatial-data run. This produces both `karhutlaguard-grid-2026` and `karhutlaguard-forecast-2026` in the new workflow run. Copy that new run ID from the Actions URL.

On the backend host, install the Python dependencies and set a GitHub token with read access to Actions artifacts:

```bash
python -m pip install -r backend/requirements.txt
export KARHUTLAGUARD_GITHUB_TOKEN=YOUR_GITHUB_TOKEN
```

Then install the two small runtime artifacts. Use the new spatial-forecast workflow run ID for both arguments because both artifacts are published by that run:

```bash
python backend/scripts/install_forecast_artifacts.py \
  --spatial-run-id NEW_FORECAST_RUN_ID \
  --forecast-run-id NEW_FORECAST_RUN_ID \
  --output-dir /mnt/karhutlaguard-2026
```

Configure the backend service to use that persistent directory:

```text
KARHUTLAGUARD_SPATIAL_DATA_DIR=/mnt/karhutlaguard-2026
```

After restarting the API, verify:

```bash
curl http://localhost:8000/api/forecast/readiness
curl "http://localhost:8000/api/forecast/grid?bbox=94,-11,142,6&horizon=T%2B1&limit=5000"
```

The installer validates the artifact names and forecast snapshot schema, stages the files, and replaces the runtime files. The API serves the precomputed research snapshot only; it does not train a model. Keep the token out of the repository and shell history where possible. The runtime directory must persist across backend restarts.
