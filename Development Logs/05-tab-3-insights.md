# 05 — Tab 3: Forecast Insights

**Dokumentasi konsolidasi:** 2026-12-23

## Goal

Menyediakan ruang untuk menelaah faktor lingkungan, explainability, dan skenario tanpa menyajikan demo sebagai kesimpulan model.

## Changes

- Menambahkan chart Recharts atas activity index fixture yang arbitrary dan unitless.
- Menambahkan disclaimer bahwa nilai chart bukan observasi, probabilitas, prediksi tervalidasi, atau bukti kebakaran.
- Menonaktifkan what-if di UI karena model tervalidasi belum tersedia. Backend hanya menyediakan arithmetic demo eksplisit yang ditandai illustrative, bukan prediksi.

## Decisions

- Tidak membuat feature importance palsu atau klaim kausal.
- Scenario output hanya boleh disebut simulasi hipotetis jika suatu saat model dan preprocessing yang sama digunakan serta provenance ditampilkan.

## Tests

`src/ActivityChart.test.tsx` termasuk dalam suite frontend terakhir: **8 passed**. Production build berhasil.

## Issues

- Belum ada model output nyata, feature attribution yang divalidasi, atau input lingkungan lengkap.
- Chart sekarang hanya membuktikan rendering dan state UI pada fixture sintetis.

## Next steps

Setelah forecast tervalidasi, tampilkan faktor yang benar-benar tersedia, metode explainability yang sesuai CRC Sparse, dan baseline-vs-scenario dengan label hipotesis serta batas domain input.