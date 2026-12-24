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

Install dependencies:

```bash
python -m pip install -r data/requirements-spatial.txt
```

Build the grid:

```bash
python -m data.processed.build_spatial_grid \
  --boundary data/geographic/indonesia_admin0.geojson \
  --cell-size-m 5000 \
  --out data/processed/indonesia_grid_5km.gpkg
```

Run the focused tests:

```bash
python -m pytest data/processed/tests/test_spatial_grid.py -q
```

The generated GeoPackage is a derived artifact and should be generated locally
or in the data pipeline, rather than committed as a large binary by default.

## Source-resolution policy

Never interpret resampling as new source information. For example, ERA5-Land
has a native grid of roughly 0.1 degrees (about 9–11 km across Indonesia).
When its values are joined to this 5 km target grid, record the source product,
native resolution, resampling/assignment method, and timestamp. Do not describe
the meteorological field as natively observed at 5 km.

The next ingestion stage should spatially aggregate FIRMS point detections to
these cells, and separately map coarser meteorological values with an explicit
method (nearest-cell assignment or area-weighted aggregation/intersection).
