# chat-06 — Benchmark CRC Sparse vs LSTM vs RNN

**Date:** 2026-12-24

## Goal

Membuat struktur `ML/Benchmark/` sesuai blueprint folder untuk membandingkan **CRC Sparse**, **LSTM**, dan **RNN** (RNN Elman dinamai `RNN`) berdasarkan file referensi `qru_leptospirosis_chiprs.py`, dengan metrik RMSE, MAE, R², parameter count, waktu inferensi, dan grafik perbandingan.

## Changes

- Membuat `ML/Benchmark/benchmark.py` yang mengadaptasi protokol dari `qru_leptospirosis_chiprs.py` untuk 3 model: `CRC Sparse` (memakai ulang `ML/CRC/crc_sparse.py` + `BayesianRidge`), `LSTM` (PyTorch), dan `RNN` (PyTorch Elman `tanh`).
- Menambahkan dukungan `log1p` hanya pada target `hotspot_count` dan fitur hujan/presipitasi/runoff, scaling MinMax `[-1, 1]` berbasis training set saja (anti data-leakage), rolling folds `(180, 30, 30)`, horizon `T+h` direct mapping, serta agregasi multi-grid (`--grid-id ALL`).
- Menambahkan output `results/metrics.csv`, `results/benchmark_results.json`, `results/runs_benchmark_{tag}.csv`, `results/summary_benchmark_{tag}.csv`, dan grafik PNG di `diagrams/` (RMSE & MAE vs units/params, serta bar chart total parameters).
- Menambahkan `ML/Benchmark/requirements.txt`, `ML/Benchmark/README.md`, `.gitkeep` di `results/` & `diagrams/`, serta unit test `ML/Benchmark/tests/test_benchmark.py`.

## Decisions

- Model RNN Elman dinamai `RNN` sesuai instruksi pengguna.
- Tidak mengisi `ML/Benchmark/results/` atau `diagrams/` dengan angka/grafik fiktif karena dataset grid harian aktual KarhutlaGuard (FIRMS historis + ERA5-Land) belum lengkap.
- Menggunakan `ML.CRC.crc_sparse.crc_stateful_features` secara langsung agar CRC Sparse di benchmark identik dengan modul utama.

## Tests

`.venv/bin/python -m pytest -v`: **20 passed, 1 warning** (termasuk `test_run_benchmark_all_three_models_with_plots` setelah memasang `torch==2.16.0+cpu` dan `matplotlib==3.11.2`). CLI `benchmark.py --help` berjalan normal.

## Issues

- Dataset grid harian aktual untuk training/benchmark nasional belum tersedia di repo.

## Next steps

1. Siapkan tabel grid harian aktual (FIRMS NOAA-20/21 + ERA5-Land).
2. Jalankan `ML/Benchmark/benchmark.py` untuk horizon `T+1`, `T+3`, dan `T+7`, lalu tinjau hasil `metrics.csv`, `benchmark_results.json`, dan grafik di `diagrams/`.
