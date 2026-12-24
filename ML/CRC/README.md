# CRC Sparse (pending research prototype)

Input: prepared daily CSV or Parquet with `grid_id,date,hotspot_count` and optional numeric environmental columns. Each grid must have unique, consecutive daily dates. Install the required packages with `python -m pip install -r ML/CRC/requirements.txt`; Parquet input additionally needs optional `pyarrow` (`python -m pip install pyarrow`). CSV needs no extra dependency.

Run from repository root:

```bash
python -m ML.CRC.inference prepared.csv --model crc_models.pkl --predictions crc_predictions.csv
```

This fits independent BayesianRidge readouts for T+1, T+3, and T+7, with shared CRC algorithm/seed settings. `hotspot_count` and precipitation/rainfall/runoff columns receive `log1p` before min-max bounds are fitted on chronological training rows only; temperature, soil-moisture, land-cover fractions, and peat indicators remain untransformed. It emits exactly one direct forecast per grid/horizon from that grid's latest available origin. Forecasts are not recursive. All horizon records remain `supported=false,status=pending`: this code has not had a chronological held-out evaluation on actual KarhutlaGuard data. Do not interpret output as validated or operational.
