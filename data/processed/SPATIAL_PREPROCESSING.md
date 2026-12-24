# Spatial preprocessing

## Indonesia 5 km target grid

The project uses a stable 5 km equal-area target grid for spatial indexing and
for aggregating hotspot detections. This is a modelling grid, not a claim that
all input products have 5 km native resolution.

- Grid construction CRS: EPSG:6933 (metres; equal-area).
- Output CRS: EPSG:4326.
- Boundary: `data/geographic/indonesia_admin0.geojson`.
- Cells are clipped to the national boundary. `land_fraction` records the
  clipped area divided by the full 25 km² square-cell area.
- IDs encode the global projected grid column, row, and cell size, so they do
  not depend on feature ordering or the number of cells intersecting Indonesia.

Install dependencies and build the grid:

```bash
python -m pip install -r data/requirements-spatial.txt
python -m data.processed.build_spatial_grid \
  --boundary data/geographic/indonesia_admin0.geojson \
  --cell-size-m 5000 \
  --out data/processed/indonesia_grid_5km.gpkg
python -m pytest data/processed/tests/test_spatial_grid.py -q
```

## FIRMS spatial aggregation

The historical FIRMS pipeline maps each valid VIIRS NOAA-20 SP detection into
the stable 5 km grid using EPSG:6933. Points outside the Indonesia ADM0 geometry
are excluded. All confidence classes are retained, consistent with the
historical national aggregation.

Build the sparse grid-day detection table:

```bash
python -m data.processed.build_firms_grid_dataset \
  --start 2024-01-01 --end 2025-12-31 \
  --firms-dir data/raw/firms_history \
  --boundary data/geographic/indonesia_admin0.geojson \
  --out data/processed/firms_grid_5km_2024_2025.csv
python -m pytest data/processed/tests/test_firms_grid_dataset.py -q
```

The CSV is intentionally sparse: it contains only grid/date pairs with one or
more detections. Its `.meta.json` sidecar records dates actually covered by
successfully acquired FIRMS chunks. On a covered date, an omitted grid/date
pair means zero detections. On an uncovered date, the value is missing, not
zero. Keep that distinction when constructing model-ready daily panels.

The generated GeoPackage and CSV are derived artifacts. Generate them locally
or in the data pipeline rather than committing large outputs by default.

## Source-resolution policy

Never interpret resampling as new source information. ERA5-Land has a native
grid of roughly 0.1 degrees (about 9–11 km across Indonesia). When its values
are joined to this 5 km target grid, record the source product, native
resolution, spatial assignment/aggregation method, and timestamp. Do not
describe the meteorological field as natively observed at 5 km.
