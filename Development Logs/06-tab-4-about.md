# 06 — Tab 4: About

**Dokumentasi konsolidasi:** 2026-12-23

## Goal

Menjelaskan tujuan proyek, sumber data, model, teknologi, dan batas penggunaan demo.

## Changes

- Membuat halaman About dengan bagian tujuan, provenance, forecast status, dan batasan.
- Memperbarui README proyek untuk mencantumkan data yang benar-benar tersedia, CRC research prototype, kebutuhan validator, serta blocker sumber.
- Menjaga daftar teknologi sesuai implementasi: React/TypeScript/Vite, Tailwind, MapLibre, Recharts, FastAPI/Pydantic/Uvicorn, serta paket ML di `ML/CRC/`.

## Decisions

- Status sumber dicatat sebagai acquired, limited sample, atau blocked; sumber yang tertunda tidak disebut sudah terintegrasi.
- Attribution/license dan keterbatasan boundary/WorldCover/peatland dirujuk ke `data/manifest.json` dan `data/README.md`.
- About tidak menjanjikan penggunaan operasional atau performa model.

## Tests

Build TypeScript/Vite berhasil; konten berada dalam dashboard utama. Tidak ada tes About terpisah saat ini.

## Issues

- Detail tim belum ditambahkan karena belum ada informasi roster yang disepakati.
- Status halaman dapat menjadi stale jika model atau dataset berubah tanpa pembaruan dokumentasi.

## Next steps

Perbarui halaman dan manifest bersamaan saat menambah sumber/model; tambahkan roster hanya setelah tim memberi nama/peran final.