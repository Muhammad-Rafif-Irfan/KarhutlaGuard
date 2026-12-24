# 04 — Tab 2: Forecasting

**Dokumentasi konsolidasi:** 2026-12-23

## Goal

Menyiapkan antarmuka forecasting dan implementasi CRC Sparse multi-horizon tanpa mengklaim dukungan prediksi sebelum validasi.

## Changes

- UI Forecasting tetap menampilkan status snapshot unavailable dan horizon T+1/T+3/T+7 pending.
- Menambahkan `ML/CRC/crc_sparse.py`, `preprocessing.py`, dan `inference.py` beserta tests, requirements, dan README.
- Mengadaptasi reservoir CRC Sparse: seed, recurrent mask 10%, zero diagonal, spectral radius 0.9, tanh state, fitur input+state, dan BayesianRidge readout.
- Membuat readout langsung terpisah per horizon. Satu output per grid dan horizon memakai origin terbaru; count dan rainfall/precipitation/runoff mendapat log1p, scaler dibatasi pada data training.

## Decisions

- Horizon mengubah indeks target T+h; arsitektur reservoir/readout tidak diganti.
- Mode yang dibuat adalah direct horizon mapping, bukan rekursif.
- `supported=false` dan `status=pending` dipertahankan untuk semua horizon sampai evaluasi kronologis pada data aktual selesai.
- Model belum disambungkan ke API atau UI.

## Tests

Tes ML fokus **8 passed**; seluruh Python tests **12 passed**. CLI `python -m ML.CRC.inference --help` berjalan.

## Issues

- Belum ada dataset lengkap `grid_id,date,hotspot_count` untuk training/backtest.
- FIRMS dan ERA5-Land native masih memerlukan kredensial; cuaca yang tersedia hanya sampel kecil.
- Tidak ada metrik atau forecast operasional yang bisa dilaporkan.

## Next steps

Bangun panel daily per grid dengan missingness/provenance terjaga; evaluasi persistence dan baseline musiman dengan split kronologis dan test holdout; tinjau horizon; kemudian baru publikasikan snapshot model/version ke API.