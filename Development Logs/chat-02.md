# chat-02 — Data dan CRC Sparse

**Dokumentasi konsolidasi:** 2026-12-23. Ringkasan, bukan transkrip verbatim.

## Goal

Menjalankan dua implementasi paralel: akuisisi dataset yang tersedia untuk Indonesia dan adaptasi CRC Sparse dengan perbedaan horizon saja.

## Changes

- Diunduh boundary nasional; 93 tile WorldCover 2021 v200 (sekitar 1.37 GB); workbook harmonized peatland dan grid SimU 5 arcminute (26,883 poligon); serta sampel cuaca Open-Meteo 6 titik/5 hari.
- Dibuat CRC Sparse multi-horizon direct mapping dan tests; output satu per grid per horizon.
- Ditambah manifest, provenance/license notes, validator, dan catatan kebutuhan Pillow.

## Decisions

FIRMS MAP_KEY dan CDS credentials tidak dikarang atau disimpan. Cuaca sample bukan ERA5-Land native; WorldCover bbox tiles bukan pixel-clipped; peat workbook perlu join ke SimU. Semua horizon tetap pending/unsupported tanpa backtest aktual.

## Tests

`validate_sources.py`, `validate_peat.py`, `validate_worldcover.py`, `verify_manifest.py` lulus setelah Pillow terpasang; 93 tile sizes/checksums diverifikasi. Suite Python: 12 passed. CRC focused: 8 passed.

## Issues

Belum ada FIRMS detections, native ERA5-Land, atau complete daily grid training table. Data saat ini belum cukup untuk backtest nasional.

## Next steps

Konfigurasikan kredensial secara lokal dengan aman, tarik periode data yang ditetapkan, buat grid-daily feature table, cek missingness, lalu evaluasi baseline dan CRC dengan test holdout.