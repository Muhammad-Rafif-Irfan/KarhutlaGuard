# chat-01 — MVP foundation

**Dokumentasi konsolidasi:** 2026-12-23. Ringkasan, bukan transkrip verbatim.

## Goal

Membuat KarhutlaGuard dari awal sebagai demo hackathon sesuai dua file draw.io dan stack yang ditentukan, tanpa mengulang siklus audit.

## Changes

Dibuat frontend landing + empat tab, FastAPI demo API, fixture sintetis yang dilabel, tes awal, dan dokumentasi run lokal. Forecast UI/API mempertahankan status unavailable/pending.

## Decisions

Detail MVP kecil diputuskan mandiri dalam batas blueprint. Tidak mengarang data atau angka benchmark; satu backend modular lebih sederhana daripada microservices.

## Tests

Verifikasi lanjutan mencatat 8 tes frontend, 12 tes Python, dan build sukses. Perubahan terbaru peta dan data juga punya pemeriksaan khusus tercatat di log area produk.

## Issues

Pada sesi awal ditemukan chunk frontend besar dan warning deprecation Starlette/httpx. Keduanya belum menghalangi local build/test.

## Next steps

Tambah dataset nyata dan pipeline hanya dengan provenance, lisensi, evaluasi temporal, serta acceptance criteria yang jelas.