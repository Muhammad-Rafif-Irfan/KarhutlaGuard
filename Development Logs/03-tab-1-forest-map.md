# 03 — Tab 1: Forest Fire Map

**Dokumentasi konsolidasi:** 2026-12-23

## Goal

Mengganti peta skematis statis dengan peta interaktif MapLibre sambil menjaga perbedaan antara marker demo dan observasi hotspot nyata.

## Changes

- Menggunakan style basemap keyless OpenFreeMap dengan atribusi OpenMapTiles/OpenStreetMap.
- Menambahkan pan/zoom MapLibre, kontrol zoom, **Reset to Indonesia**, filter wilayah dari fixture, dan toggle **Show DEMO locations**.
- Menampilkan nol marker saat layer demo dimatikan; marker selalu berasal dari fixture sintetis.
- Layer FIRMS, batas administrasi rinci, land cover, peatland, dan forecast yang belum tersedia tidak ditampilkan sebagai data nyata.
- Menambahkan `src/mapState.ts` dan `src/mapState.test.ts`.

## Decisions

- Tidak memuat boundary GeoJSON 18 MB ke browser; basemap menyediakan konteks geografi umum. Ini bukan pengganti boundary resmi untuk analisis.
- Tidak mengarang provinsi/kabupaten atau koordinat observasi. Filter hanya bekerja pada lima lokasi demo yang ada.
- Jika style eksternal gagal, peta memakai background lokal; marker demo tetap diberi provenance.

## Tests

- Tes filter/toggle/reset lulus; suite frontend terakhir **8 passed**.
- Browser smoke check: canvas dan basemap termuat; atribusi dan kontrol zoom muncul; filter Riau menghasilkan satu marker demo; toggle mematikan marker; reset memulihkan lima marker. Tidak ada runtime error browser yang tertangkap.
- `npm run build` berhasil.

## Issues

- Basemap memerlukan koneksi jaringan. Fallback lokal tidak menyediakan tile atau batas administrasi resmi.
- Belum ada FIRMS, batas ADM1/ADM2, atau layer raster untuk land cover/gambut di UI.
- Schematic marker masih demo, bukan hasil akuisisi data.

## Next steps

Integrasikan layer hanya setelah sumber valid tersedia; tambahkan filter tanggal/wilayah berbasis kolom nyata, legend dan provenance per layer, serta uji fallback offline dan interaksi peta tambahan.