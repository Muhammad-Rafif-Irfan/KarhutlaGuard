# chat-03 — Peta interaktif dan dokumentasi

**Dokumentasi konsolidasi:** 2026-12-23. Ringkasan, bukan transkrip verbatim.

## Goal

Mengganti skema peta statis dengan peta MapLibre yang bisa dipakai untuk demo, lalu memastikan folder Development Logs dari draw.io dicatat.

## Changes

Peta memakai OpenFreeMap, kontrol zoom, filter wilayah fixture, toggle marker DEMO, dan reset ke Indonesia. Ditambahkan tes state map. Folder Development Logs dibuat berisi log enam area produk serta ringkasan sesi prompt.

## Decisions

Marker tetap synthetic; data real yang belum ada tidak digambar. Boundary GeoJSON 18 MB tidak dikirim ke browser. Basemap dari layanan eksternal memakai fallback lokal.

## Tests

Browser smoke check menunjukkan basemap dan attribution termuat; filter Riau memberi satu marker demo; toggle mematikan marker; reset memulihkan tampilan. Tidak ada runtime error yang tertangkap. Frontend tests 8 passed, build sukses.

## Issues

Fallback offline tidak menyediakan basemap atau boundary rinci. Marker demo bukan deteksi FIRMS.

## Next steps

Tambahkan layer real hanya setelah sumber/lisensi/CRS diverifikasi; uji offline secara eksplisit; pertahankan log ini sebagai ringkasan dan buat catatan per sesi berikutnya tanpa mengganti fakta historis.