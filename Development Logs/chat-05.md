# chat-05 — FIRMS ulang dan diagnosis S-NPP

**Date:** 2026-12-23 UTC

## Goal

Ulangi permintaan FIRMS yang menghasilkan CSV kosong, lalu tentukan apakah masalahnya berasal dari API/bbox atau dari source satelit.

## Changes

- Mengulang request API untuk ketiga stream VIIRS NRT dengan key yang dibaca dari attachment hanya di proses sementara; tidak menyimpan key.
- Query yang sama: bbox `95,-12,142,7`, `day_range=5`, diambil pada 2026-12-23 16:37:33–16:37:38 UTC.
- Mengambil respons terpisah tanpa menggabungkan atau mendeduplikasi lintas satelit:
  - `VIIRS_SNPP_NRT`: 0 record, header-only 122 bytes.
  - `VIIRS_NOAA20_NRT`: 660 record; tanggal akuisisi 2026-12-19 sampai 2026-12-23; 55,078 bytes.
  - `VIIRS_NOAA21_NRT`: 709 record; tanggal akuisisi 2026-12-19 sampai 2026-12-23; 59,107 bytes.
- Memperbarui `data/manifest.json`, `data/README.md`, `fetch_firms_recent.py`, dan `validate_ingestion_probes.py`.

## Diagnosis

Format request dan bbox berfungsi: dua stream aktif memberi data pada tanggal serta area yang diminta. Penyebab respons kosong sebelumnya ialah sumber `VIIRS_SNPP_NRT`: NASA FIRMS menyatakan cakupan temporal S-NPP berakhir 2026-11-02, sebelum window 19–23 Desember 2026. Karena itu hasil kosong tersebut bukan bukti bahwa Indonesia tidak memiliki deteksi. NOAA-20 dan NOAA-21 harus dipakai untuk data terbaru; data detections tetap bukan konfirmasi kebakaran.

## Tests

The updated fetch script was exercised against all three streams and returned HTTP 200 for each: SNPP 0, NOAA-20 660, NOAA-21 709. `validate_ingestion_probes.py` passed checks for all row counts, dates, bbox coordinates, file sizes, and SHA-256 checksums. `validate_sources.py`, `validate_peat.py`, `validate_worldcover.py`, and `verify_manifest.py` all passed; manifest contains 9 dataset entries and all 93 WorldCover tile hashes matched. `python -m json.tool data/manifest.json` and `py_compile` for the changed Python scripts passed. `git diff --check -- data "Development Logs"` returned exit 0 with no output.

## Issues

- Ini hanya lima hari terbaru dalam bbox, bukan data historis atau cakupan temporal lengkap.
- Tidak ada penyaringan confidence atau deduplikasi lintas sensor; data mentah dipertahankan.
- Sampel mentah tidak otomatis menjadi target grid harian untuk model.

## Next steps

Lanjutkan hanya dengan acquisition job yang menentukan periode historis dan kebijakan kualitas/confidence lebih dahulu; jangan menganggap deteksi kosong sebagai nol activity atau mengaktifkan forecast sebelum data grid dan evaluasi temporal tersedia.
