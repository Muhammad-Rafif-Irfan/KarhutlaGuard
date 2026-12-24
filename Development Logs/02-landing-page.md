# 02 — Landing Page

**Dokumentasi konsolidasi:** 2026-12-23

## Goal

Menyampaikan tujuan KarhutlaGuard, konteks masalah, status bukti model, dan jalur masuk ke demo.

## Changes

- Membuat `src/Landing.tsx` dan styling dalam `src/style.css`.
- Menambahkan identitas proyek, ringkasan masalah/solusi, area benchmark, dan CTA **Start Demo** menuju dashboard.
- Menambahkan tes Landing untuk render konten dan perpindahan ke demo.

## Decisions

- Benchmark tidak menampilkan angka performa atau klaim model tanpa hasil eksperimen yang dapat diverifikasi.
- Konten memberi tahu bahwa data demo bersifat sintetis dan tidak mewakili kebakaran.
- Tombol Start Demo membuka workspace lokal; tidak memicu permintaan prediksi.

## Tests

`src/Landing.test.tsx` termasuk dalam verifikasi terakhir: suite frontend **8 passed**. `npm run build` berhasil.

## Issues

- Bagian benchmark belum dapat diisi MAE/RMSE/R² atau perbandingan model karena belum ada evaluasi pada data karhutla.
- Bundle frontend masih mendapat warning ukuran chunk >500 kB.

## Next steps

Isi benchmark hanya dari eksperimen holdout yang tersimpan beserta konfigurasi, tanggal split, seed, dan baseline.