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

## ERA5-Land source-cell mapping

ERA5-Land is retained at its native grid. The mapping builder creates a
time-invariant lookup from each 5 km target-cell centroid to its nearest
ERA5-Land native grid-cell centre. It writes one row per target cell, including
the native latitude/longitude indices, source coordinates, and great-circle
distance. It does **not** copy meteorological values into every target cell,
interpolate fields, or increase source resolution.

Build the lookup after generating the target GeoPackage:

```bash
python -m data.processed.build_era5land_grid_mapping \
  --grid data/processed/indonesia_grid_5km.gpkg \
  --source data/raw/era5land_history/era5land_2024-01.nc \
  --out data/processed/era5land_to_grid_5km.csv
python -m pytest data/processed/tests/test_era5land_grid_mapping.py -q
```

The CSV has a JSON sidecar with source file, coordinate dimensions, verified
variables, mapping method, and nearest-source distance statistics. The
lookup is based on the first monthly file's coordinate grid; all monthly
files must use the same grid before this lookup is reused.

The downloaded history contains two snapshots per day (00:00 and 12:00 UTC).
This mapping step does not convert those snapshots into daily statistics.
In particular, `tp` is preserved as supplied: do not average its two values
or call either snapshot a daily precipitation total without first verifying
the ERA5-Land accumulation convention and the exact timestamps in the files.
Missing values must remain missing.

## Source-resolution policy

Never interpret resampling as new source information. ERA5-Land has a native
grid of roughly 0.1 degrees (about 9–11 km across Indonesia). When its values
are joined to this 5 km target grid, retain the source-cell indices,
coordinates, mapping method, and distance. Do not describe the meteorological
field as natively observed at 5 km.

## ERA5-Land daily feature extraction

After the native-cell lookup has been generated, create daily per-grid features
from the monthly NetCDF files:

```bash
python -m pip install -r data/requirements-spatial.txt
python -m data.processed.build_era5land_daily_features \
  --mapping data/processed/era5land_to_grid_5km.csv \
  --input-dir data/raw/era5land_history \
  --out-dir data/processed/era5land_grid_daily \
  --start-month 2024-01 --end-month 2025-12
python -m pytest data/processed/tests/test_era5land_daily_features.py -q
```

The script writes one Zstandard-compressed Parquet file and one metadata JSON
sidecar per month. Each row is a `grid_id` and UTC date. Temperature and top
soil-water content are retained as separate 00:00 and 12:00 UTC snapshots;
they are not labelled as full-day means. Temperature is converted from K to
degrees Celsius, precipitation from metres to millimetres, and soil-water
content remains in m3 m-3.

**Precipitation date convention:** ECMWF documents that ERA5-Land accumulated
fields at 00:00 UTC represent the 24 hours ending at that timestamp. Therefore
the value at `D+1 00:00 UTC` is assigned to date `D`. The 12:00 UTC
accumulation is not averaged with the 00:00 value. The final date of a month
uses the next month's 00:00 record. If the following month is unavailable,
that date's precipitation remains missing; the script does not impute zero.

The daily feature builder validates source units and preserves missing values.
It requires the adjacent monthly file for the last day's precipitation. With
the currently acquired archive ending at December 2025, precipitation for
2025-12-31 remains missing until the January 2026 file is acquired.

## Peatland attributes on the 5 km grid

The peatland source is a harmonized SimU dataset: the workbook sheet
`SimU_PeatType_Map` contains attributes keyed by SimU identifier, while the
matching polygon layer provides SimU geometry. The builder joins the workbook
to polygons by identifier, intersects those polygons with the target 5 km grid
in EPSG:6933, and area-weights numeric peat/mineral attributes for each target
cell. It does not infer peat presence from a centroid.

Run:

```bash
python -m pip install -r data/requirements-spatial.txt
python -m data.processed.build_peat_grid_features \
  --grid data/processed/indonesia_grid_5km.gpkg \
  --simu data/geographic/ind_simu_v01/SpatialReference/IND_SimU_v01.shp \
  --workbook data/raw/indonesia_peat_dataset_v01.xlsx \
  --out data/processed/peat_grid_5km.parquet
python -m pytest data/processed/tests/test_peat_grid_features.py -q
```

The script detects the SimU join identifier from supported field-name variants
and checks that the workbook key is unique. It carries numeric workbook fields
whose names indicate peat, organic, mineral, fraction, percent, proportion,
share, or area. Original units are retained. The output is area-weighted and
does not convert source values to percentages automatically. Cells with no
SimU overlap are omitted from the sparse feature file and remain missing when
joined to the complete target grid. The metadata sidecar records match counts,
overlap coverage, and the aggregation method.

The source peat layer is a harmonized model input. Its attributes should not be
described as field measurements at 5 km resolution.

## ESA WorldCover class fractions on the 5 km grid

The acquired source contains 93 ESA WorldCover 2021 v200 Map GeoTIFF tiles.
Tiles are EPSG:4326, 36,000 x 36,000 pixels, nominal 10 m. They were selected
by tile footprint against the Indonesia bounding box; they are not themselves
clipped to the national boundary. The builder clips sampling to the geometry
of each target grid cell, which is already clipped to the Indonesia ADM0
boundary.

Build class-composition features:

```bash
python -m pip install -r data/requirements-spatial.txt
python -m data.processed.build_worldcover_grid_features \
  --grid data/processed/indonesia_grid_5km.gpkg \
  --tiles data/raw/worldcover_2021_v200_tiles \
  --out data/processed/worldcover_grid_5km.parquet \
  --sample-factor 10
python -m pytest data/processed/tests/test_worldcover_grid_features.py -q
```

The default sampling factor of 10 uses nearest-neighbour decimation of each
source window, approximately one sample per 100 m at the source latitude.
Set `--sample-factor 1` for a full-resolution 10 m scan (substantially more
I/O and CPU). The builder calculates cosine(latitude)-weighted class
proportions for the valid sampled pixels inside each clipped grid cell.
It outputs one row per grid cell, class fractions, approximate class areas,
sample/valid pixel counts, and a valid-coverage fraction. Class fractions are
conditional on valid samples and sum to one when valid samples exist. NoData
and class 0 are excluded, not treated as a land-cover class. Cells with no
valid samples retain missing class fractions.

Class code fields use the WorldCover Map legend: 10 tree cover, 20 shrubland,
30 grassland, 40 cropland, 50 built-up, 60 bare/sparse vegetation, 70
snow/ice, 80 permanent water, 90 herbaceous wetland, 95 mangroves, and 100
moss/lichen. The output and sidecar record source year, tile count, sampling
factor, approximate sampling interval, and coverage diagnostics.

This is a 2021 static land-cover covariate. It is not a yearly changing
feature, and the default 100 m decimation is an area-composition approximation
rather than an exact 10 m pixel overlay. The class-area columns are scaled
using valid sample coverage and clipped target-cell area; they are labelled
approximate. Do not interpret them as exact surveyed areas.

## Unified grid-daily model feature panel

After building the grid, FIRMS aggregation, ERA5-Land daily features, and the
static peatland and WorldCover features, assemble the model-ready panel:

```bash
python -m data.processed.build_grid_daily_dataset \
  --grid data/processed/indonesia_grid_5km.gpkg \
  --firms data/processed/firms_grid_5km_2024_2025.csv \
  --era5-dir data/processed/era5land_grid_daily \
  --peat data/processed/peat_grid_5km.parquet \
  --worldcover data/processed/worldcover_grid_5km.parquet \
  --out-dir data/processed/model_dataset \
  --start-month 2024-01 --end-month 2025-12
python -m pytest data/processed/tests/test_grid_daily_dataset.py -q
```

The assembler writes one Zstandard Parquet file per month plus a manifest.
It streams one grid-day at a time into the monthly Parquet writer rather than
materializing the full two-year national panel in memory. It validates unique
grid and grid/date keys and requires ERA5-Land to cover the complete target
grid for each date. Static layers are left-joined by `grid_id`.

FIRMS coverage is read from the aggregation sidecar. Missing grid/date pairs
become zero only on explicitly covered dates; all FIRMS counts remain null on
uncovered dates. The target `firms_hotspot_count` is a VIIRS thermal-anomaly
count, not a confirmed-fire label. ERA5-Land and static-layer missing values
are never zero-filled. Peatland and WorldCover inputs are optional at runtime
if their source outputs have not yet been generated; their inclusion is
recorded in the manifest.

