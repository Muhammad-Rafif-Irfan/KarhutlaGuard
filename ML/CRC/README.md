# CRC Sparse (pending research prototype)

Input: prepared daily CSV or Parquet with `grid_id,date,hotspot_count` and optional numeric environmental columns. Each grid must have unique, consecutive daily dates. Install the required packages with `python -m pip install -r ML/CRC/requirements.txt`; Parquet input additionally needs optional `pyarrow` (`python -m pip install pyarrow`). CSV needs no extra dependency.

Run from repository root:

```bash
python -m ML.CRC.inference prepared.csv \\\n  --model crc_models.pkl \\\n  --predictions crc_predictions.csv \\\n  --holdout-predictions crc_holdout_predictions.csv \\\n  --evaluation crc_holdout_metrics.csv
```

This fits independent BayesianRidge readouts for T+1, T+3, and T+7, with shared CRC algorithm/seed settings. `hotspot_count` and precipitation/rainfall/runoff columns receive `log1p` before min-max bounds are fitted on chronological training rows only; temperature, soil-moisture, land-cover fractions, and peat indicators remain untransformed. It emits exactly one direct forecast per grid/horizon from that grid's latest available origin. Forecasts are not recursive. All horizon records remain `supported=false,status=pending`. The CLI now also performs rolling-origin chronological holdout evaluation: only samples whose target dates are strictly after the global training cutoff are scored. It reports MAE/RMSE for CRC and a persistence baseline (the origin-day hotspot count), plus per-horizon sample and date coverage. This is a daily rolling-origin evaluation, not a single fixed-origin 7-day forecast. The evaluation output is still marked `supported=false`; passing code tests or evaluating synthetic data does not establish skill on the real KarhutlaGuard dataset. Do not interpret forecasts as operational.

## Preparing the spatial grid-daily panel

After the preprocessing pipeline has created monthly files in
`data/processed/model_dataset/`, prepare a CRC-compatible dataset:

```bash
python -m pip install -r ML/CRC/requirements.txt
python -m ML.CRC.prepare_spatial_dataset \
  --panel-dir data/processed/model_dataset \
  --out data/processed/crc_daily_dataset.parquet \
  --min-segment-days 30
```

For a geographically bounded experiment, pass `--bbox WEST SOUTH EAST NORTH`
using the chosen study-area boundary's longitude/latitude bounds. The adapter
selects target grid cells by centroid. Without a bounding box, all national
grid cells are selected, which can require substantial memory.

The adapter renames `firms_hotspot_count` to the CRC input target
`hotspot_count`, excludes dates not covered by FIRMS, and retains only
consecutive segments with complete ERA5-Land inputs. It does not impute
missing observations. Static columns with incomplete spatial coverage are
excluded as whole features rather than assigning zero to unobserved peatland
or land-cover values. The report sidecar lists retained cells, dates, and
features. FIRMS detections remain thermal anomalies, not confirmed fire labels.

This step prepares data only. It does not establish forecast skill; the
chronological holdout evaluation must be completed before any horizon is
marked supported or operational.


## Forecast experiment from the standalone 2026 spatial artifact

The 2026 extension artifact is intentionally independent of the 2024–2025 baseline. Do not concatenate the two periods or rebuild the baseline as part of this experiment. The standalone artifact contains the 5 km target grid and 12 monthly grid-daily Parquet panels; peatland and WorldCover static features are not included.

Run the dedicated GitHub Actions workflow from branch `feature/spatial-grid-5km`:

- Workflow: `.github/workflows/spatial-forecast-2026.yml`
- Source artifact run ID: `51827078143` (or another successful 2026 extension run)
- Candidate sample: 1,200 nationally stratified grid cells
- Minimum continuous complete segment: 30 days
- Chronological training fraction: 0.8; remaining dates form the holdout

The workflow validates the standalone calendar-year manifest, prepares only eligible grid cells, and evaluates CRC Sparse at T+1, T+3, and T+7 against persistence. It uploads `karhutlaguard-forecast-2026`, including the research-preview snapshot and prepared dataset with its eligibility report.

FIRMS uncovered dates and incomplete ERA5-Land daily features are excluded from eligible segments, never imputed as zero. The resulting experiment is a single-year retrospective holdout, not evidence of multi-year generalization or operational forecasting. The snapshot remains `research_preview` and `operational=false`.

### Benchmark final dengan hyperparameter terbaik

Workflow membekukan konfigurasi terbaik dari artifact validasi-only pada run 51547455574 (https://github.com/Muhammad-Rafif-Irfan/KarhutlaGuard/actions/runs/51547455574). Model yang dibandingkan hanya **CRC Sparse, RNN, dan LSTM**; GRU dan baseline lain tidak masuk ke dua benchmark ini.

Konfigurasi dipilih terpisah untuk T+1, T+3, dan T+7:
- CRC Sparse: unit 192 untuk T+1/T+3; unit 256 untuk T+7. Density 0.03 dan leak rate 0.3; spectral radius, input scale, dan Ridge alpha mengikuti hasil tuning per horizon.
- RNN dan LSTM: 64 unit, dengan lookback, optimizer, learning rate, weight decay, dropout, jumlah layer, dan batch size mengikuti konfigurasi terbaik per horizon.

`benchmark_capacity_comparison.py` mengevaluasi error per ukuran unit pada chronological rolling holdout dan melaporkan trainable/fixed/total parameter count. Diagram total parameter memakai warna berbeda untuk setiap model. Capacity benchmark tetap melakukan sweep 12 ukuran unit (32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400). Hyperparameter terbaik per model/horizon dikunci; hanya jumlah unit yang divariasikan. Model yang disertakan hanya CRC Sparse, RNN, dan LSTM.

`benchmark_timeline.py` menghasilkan prediksi harian pada holdout untuk T+1, T+3, dan T+7. Kedua benchmark memakai 3 seeds, expanding chronological folds (train 365 hari, validation 60 hari, test 60 hari, step 60 hari), dan early stopping berbasis validation. Hyperparameter tidak dituning ulang pada test fold. Output disimpan sebagai artifact `crc-tuned-capacity-benchmark` dan `crc-forecast-timeline-benchmark`.

Dataset masih satu seri agregat nasional (`grid_id=ALL`), bukan validasi spasial grid 5 km. Hasil tidak boleh ditafsirkan sebagai performa prediksi spasial atau forecast operasional.
