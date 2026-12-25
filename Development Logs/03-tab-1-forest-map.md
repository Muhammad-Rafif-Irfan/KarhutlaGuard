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

 
## Spatial readiness integration — 2026-12-25

- Added backend `GET /api/spatial/readiness` to report whether the generated 5 km grid and daily panel are installed in the API runtime.
- Added a Forest Fire Map readiness panel that reads this endpoint and reports grid cells, month coverage, grid/panel presence, peatland and WorldCover feature flags, and whether a map layer is actually connected.
- The UI explicitly distinguishes preprocessing artifacts from deployed map layers; it does not draw synthetic grid cells or imply that CI artifacts are already mounted.
- Backend tests cover the missing-artifact state and a one-month pilot state. CI for commit `ef3170e` completed successfully across backend, frontend, CRC, and spatial preprocessing jobs.
- Frontend integration commits `6266bff` and `4cce4f0` are pushed. CI run `51680884462` was queued at the time of this update.
- Next: make the artifact install/mount path explicit in deployment, then add a real vector/grid endpoint and MapLibre fill layer only after the generated GeoPackage and panel schema are validated.


## Spatial grid and daily cell detail — 2026-12-25

- Added `GET /api/spatial/grid?bbox=minLon,minLat,maxLon,maxLat` to return viewport-filtered GeoJSON from the generated GeoPackage. The endpoint validates WGS84 bounds and limits responses to 5,000 features.
- Connected the MapLibre map to the real 5 km target-grid polygons. Requests are made at zoom level 4 or higher and stale viewport responses are ignored.
- Clicking a cell now requests `GET /api/spatial/cell/{grid_id}`. The API reads only the selected cell/date row from the matching monthly Parquet panel using PyArrow filters; the date defaults to the panel's latest date.
- The selected-cell panel shows daily FIRMS coverage/count, ERA5-Land daily features, and any available static peatland/WorldCover attributes. Missing values remain missing; FIRMS zero counts are only meaningful when `firms_covered` is true.
- Readiness now reports the grid map layer independently from daily panel availability, so the map can still work when only the GeoPackage is installed.
- The API runtime must mount the generated artifacts under `KARHUTLAGUARD_SPATIAL_DATA_DIR` (default: `backend/data/processed` relative to the repository root). CI artifacts are not automatically deployed to the API runtime.
- Data interpretation remains constrained: FIRMS rows are VIIRS thermal-anomaly detections, ERA5-Land values retain native source-resolution provenance, peat attributes are harmonized/area-weighted, and WorldCover is static 2021 sampled composition.
