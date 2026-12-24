# 01 — Project Architecture

**Dokumentasi konsolidasi:** 2026-12-23

## Goal

Menerjemahkan Product Blueprint dan Folder & Tech Stack draw.io menjadi MVP hackathon yang bisa dijalankan tanpa menunggu pipeline operasional.

## Changes

- Membuat frontend React + TypeScript + Vite dengan halaman Landing dan empat tab produk.
- Menyiapkan FastAPI modular monolith, API status/demo, serta struktur `ML/CRC/` dan `data/`.
- Menambahkan data provenance, batasan ilmiah, test suites, dan instruksi local run.
- Membuat folder `Development Logs/` dan catatan area produk sesuai struktur draw.io.

## Decisions

- CRC Sparse tetap di Python; frontend tidak memuat logika model.
- Observed, predicted, simulated, dan synthetic demo dipisah dan dilabel jelas.
- Forecast tetap scheduled-snapshot-only; tidak ada tombol yang memicu inference.
- Repository memakai file sedikit dan pembagian scope berdasarkan folder; layanan eksternal belum diintegrasikan ke API/UI.

## Tests

Snapshot verifikasi saat log disusun: seluruh Python tests **12 passed**; frontend **8 passed**; production build berhasil. Data validators untuk boundary, peat, WorldCover, dan manifest berhasil setelah memasang Pillow dari `data/requirements-validation.txt`.

## Issues

- Belum ada data hotspot FIRMS atau ERA5-Land native karena kredensial sumber belum tersedia.
- CRC belum diuji pada daily grid dataset KarhutlaGuard dan belum terhubung ke backend/UI.
- Bundle JavaScript melewati warning Vite 500 kB; basemap MapLibre bergantung koneksi ke OpenFreeMap.

## Next steps

1. Tambahkan FIRMS MAP_KEY dan akses CDS secara lokal melalui environment aman, tanpa commit secret.
2. Siapkan dataset daily per grid dengan provenance, missingness, dan split temporal yang terdokumentasi.
3. Jalankan backtest dan baseline; baru setelah itu evaluasi dukungan horizon.
4. Hubungkan snapshot hasil yang ditinjau ke API/UI dan uji deployment Vercel + Render.