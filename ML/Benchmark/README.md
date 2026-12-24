# ML Benchmark — CRC Sparse vs LSTM vs RNN

Skrip benchmark kapasitas model diadaptasi dari protokol referensi `qru_leptospirosis_chiprs.py`, dengan cakupan **3 model**:

1. **CRC Sparse** — Classical Reservoir Computing (mask sparse 10%, zero diagonal, spectral radius 0.9, `tanh`) + readout `BayesianRidge` (memakai ulang `ML/CRC/crc_sparse.py`).
2. **LSTM** — PyTorch `nn.LSTM` + `nn.Linear(hidden, 1)`, Adam (`lr=0.01`, `weight_decay=1e-4`), gradient clipping `1.0`, early stopping (`patience=12`).
3. **RNN** — PyTorch `nn.RNN` Elman (`nonlinearity="tanh"`) + `nn.Linear(hidden, 1)`, training loop & early stopping sama dengan LSTM.

## Instalasi dependensi

```bash
uv pip install --python .venv/bin/python -r ML/Benchmark/requirements.txt
```

Catatan: Parquet input juga memerlukan `pyarrow`.

## Cara menjalankan

Dari root repositori:

```bash
.venv/bin/python ML/Benchmark/benchmark.py \
  --data path/to/prepared_daily.csv \
  --horizon 1 \
  --seeds 3 \
  --epochs 300
```

Opsi utama:
- `--models "CRC Sparse" LSTM RNN` (default: ketiga model).
- `--grid-id ALL` untuk agregasi harian, atau isi `grid_id` tertentu.
- `--no-use-exog` untuk mode univariat (`hotspot_count` saja).
- `--units 32 64 128` untuk override daftar unit (default: `[32, 50, 64, 80, 100, 128, 150, 200, 256, 300, 350, 400]`).
- `--folds TRAIN VAL TEST` bila panjang dataset berbeda dari rolling folds default `(180, 30, 30)`.
- `--no-plots` jika hanya ingin menghasilkan CSV/JSON tanpa PNG.

## Output

- `results/metrics.csv` — ringkasan per model × unit × horizon (`mean_rmse`, `std_rmse`, `mean_mae`, `std_mae`, `mean_r2`, `trainable`, `fixed`, `total_params`, `mean_inference_ms`).
- `results/benchmark_results.json` — metadata eksperimen, konfigurasi, *best per model*, dan seluruh ringkasan.
- `results/runs_benchmark_{tag}.csv` — hasil mentah per fold × seed.
- `results/summary_benchmark_{tag}.csv` — ringkasan per tag eksperimen.
- `diagrams/` — grafik perbandingan:
  - `rmse_vs_units_{tag}.png`
  - `rmse_vs_total_params_{tag}.png`
  - `rmse_vs_trainable_params_{tag}.png`
  - `rmse_vs_fixed_params_{tag}.png`
  - `mae_vs_units_{tag}.png`
  - `mae_vs_total_params_{tag}.png`
  - `bar_total_params_vs_units_{tag}.png`

## Status hasil

Folder `results/` dan `diagrams/` sengaja **kosong** karena dataset grid harian aktual KarhutlaGuard (FIRMS historis + ERA5-Land) belum lengkap. Tidak ada angka benchmark fiktif yang disimpan.
