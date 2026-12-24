# chat-07 — Pipeline akuisisi historis 2024–2025 & daily dataset builder

**Date:** 2026-12-24

## Goal

Menyiapkan pipeline akuisisi historis **2 tahun (`2024-01-01` s.d. `2025-12-31`)** dan builder tabel harian agregat nasional (`grid_id="ALL"`) sebagai input aktual bagi `ML/Benchmark/benchmark.py` dan `ML/CRC/inference.py`.

## Changes

- Membuat `data/processed/fetch_firms_history.py` untuk mengambil `VIIRS_NOAA20_SP` (bbox `95,-12,142,7`) dalam chunk 10 hari yang *resumable* (731 hari = 74 chunk), tanpa filter confidence (`l`, `n`, `h` dipertahankan) dan tanpa deduplikasi.
- Membuat `data/processed/fetch_era5land_history.py` untuk mengambil bulanan `reanalysis-era5-land` (`2024-01` s.d. `2025-12`, 24 file NetCDF, variabel `2m_temperature`, `total_precipitation`, `volumetric_soil_water_layer_1`, jam `00:00` & `12:00 UTC`).
- Membuat `data/processed/build_daily_dataset.py` untuk menggabungkan chunk FIRMS dan NetCDF ERA5-Land menjadi `data/processed/daily_national_2024_2025.csv` + sidecar metadata `.meta.json`. Tanggal yang belum tercakup chunk FIRMS tetap `NaN` (tidak diisi nol).
- Menambahkan unit test `data/processed/tests/test_daily_builder.py`.

## Decisions

- Periode: `2024-01-01` s.d. `2025-12-31` (731 hari).
- Resolusi: agregat harian nasional (`grid_id="ALL"`).
- Sumber hotspot: `VIIRS_NOAA20_SP`, semua confidence (`l, n, h`), tanpa deduplikasi.
- Kredensial hanya dibaca dari environment variable (`FIRMS_MAP_KEY`, `CDS_API_KEY`), tidak disimpan ke file repo.

## Tests

`.venv/bin/python -m pytest -v`: **24 passed, 1 warning**. `py_compile` untuk ketiga skrip baru lulus.

## Issues

- `FIRMS_MAP_KEY` dan `CDS_API_KEY` belum tersedia di environment saat sesi ini, sehingga data historis 2024–2025 belum diunduh.

## Next steps

1. Jalankan `fetch_firms_history.py` dengan `FIRMS_MAP_KEY` di environment.
2. Jalankan `fetch_era5land_history.py` dengan `CDS_API_KEY` di environment.
3. Jalankan `build_daily_dataset.py` untuk membentuk `data/processed/daily_national_2024_2025.csv`.
4. Jalankan `ML/Benchmark/benchmark.py` untuk `CRC Sparse` vs `LSTM` vs `RNN`.
