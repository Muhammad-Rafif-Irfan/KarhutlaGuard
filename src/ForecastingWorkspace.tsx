import { ManualCrcUpload, type ManualForecast } from './ManualCrcUpload'
import React from 'react'
import maplibregl from 'maplibre-gl'

type ForecastHorizon = 'T+1' | 'T+3' | 'T+7'
type ForecastFeature = {
  type: 'Feature'
  geometry: { type: 'Point'; coordinates: [number, number] }
  properties: {
    grid_id?: string
    origin_date?: string
    target_date?: string
    horizon?: ForecastHorizon
    hotspot_count_prediction?: number
  }
}
type ForecastGrid = {
  type: 'FeatureCollection'
  status: string
  operational: boolean
  snapshot_id: string
  model_version: string
  horizon: ForecastHorizon
  origin_date: string | null
  feature_count: number
  truncated: boolean
  features: ForecastFeature[]
}
type ForecastReadiness = {
  status: string
  forecast_available: boolean
  operational?: boolean
  generation_mode: string
  latest_snapshot: null | { id?: string; created_at?: string; model_version?: string; origin_date?: string; grid_count?: number; prediction_count?: number }
  spatial_validation_complete: boolean
  horizons: { horizon: string; status: string; supported: boolean; snapshot_available: boolean }[]
  blockers: string[]
  message: string
  evaluation?: { horizon: string; n_grid_date_samples: number; n_grid_cells: number; mae: number; rmse: number; persistence_mae: number; persistence_rmse: number; mae_improvement_vs_persistence_pct: number | null }[]
  limitations?: string[]
}

type ManualHotspot = { id: string; latitude: number; longitude: number; note: string; recordedAt: string; source: string; confidence: string; frp: number | null; brightness: number | null; airTemperature: number | null; humidity: number | null; windSpeed: number | null; windDirection: number | null; rainfall24h: number | null; landCover: string; status: string }

type Props = {
  temporaryHotspots: ManualHotspot[]
  readiness: ForecastReadiness | null
  loading: boolean
  error: string
  onRetry: () => void
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
const EMPTY_COLLECTION = { type: 'FeatureCollection' as const, features: [] as ForecastFeature[] }

export function ForecastingWorkspace({ temporaryHotspots, readiness, loading, error, onRetry }: Props) {
  const [horizon, setHorizon] = React.useState<ForecastHorizon>('T+1')
  const [grid, setGrid] = React.useState<ForecastGrid | null>(null)
  const [gridLoading, setGridLoading] = React.useState(false)
  const [gridError, setGridError] = React.useState('')
  const mapNode = React.useRef<HTMLDivElement>(null)
  const mapRef = React.useRef<maplibregl.Map | null>(null)
  const [mapReady, setMapReady] = React.useState(false)
  const [manualForecast, setManualForecast] = React.useState<ManualForecast | null>(null)

  React.useEffect(() => {
    if (!mapNode.current || mapRef.current) return
    const fallbackStyle: maplibregl.StyleSpecification = {
      version: 8,
      sources: {},
      layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e8efe9' } }],
    }
    const map = new maplibregl.Map({
      container: mapNode.current,
      style: 'https://tiles.openfreemap.org/styles/liberty',
      center: [117, -2],
      zoom: 3.1,
    })
    mapRef.current = map
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    let fallbackApplied = false
    map.on('error', () => {
      if (!fallbackApplied) {
        fallbackApplied = true
        map.setStyle(fallbackStyle)
      }
    })
    map.on('load', () => {
      if (!map.getSource('manual-scenario')) {
        map.addSource('manual-scenario', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
        map.addLayer({ id: 'manual-scenario-circles', type: 'circle', source: 'manual-scenario', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, 6, 6, 10], 'circle-color': '#8b5bb5', 'circle-opacity': 0.88, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2 } })
      }
      if (!map.getSource('manual-crc-results')) {
        map.addSource('manual-crc-results', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
        map.addLayer({ id: 'manual-crc-results-circles', type: 'circle', source: 'manual-crc-results', paint: { 'circle-radius': 9, 'circle-color': '#2477c8', 'circle-opacity': 0.95, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2 } })
      }
      if (!map.getSource('forecast-results')) {
        map.addSource('forecast-results', { type: 'geojson', data: EMPTY_COLLECTION })
        map.addLayer({
          id: 'forecast-results-circles',
          type: 'circle',
          source: 'forecast-results',
          paint: {
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, 3, 5, 5, 8, 8],
            'circle-color': ['interpolate', ['linear'], ['coalesce', ['get', 'hotspot_count_prediction'], 0], 0, '#2166ac', 0.1, '#67a9cf', 0.25, '#fddc6c', 0.5, '#f28e2b', 1, '#b2182b'],
            'circle-opacity': 0.9,
            'circle-stroke-color': '#ffffff',
            'circle-stroke-width': 1,
          },
        })
      }
      map.on('click', 'forecast-results-circles', event => {
        const feature = event.features?.[0]
        if (!feature?.properties) return
        const properties = feature.properties
        const count = Number(properties.hotspot_count_prediction)
        new maplibregl.Popup({ closeButton: true, maxWidth: '260px' })
          .setLngLat(event.lngLat)
          .setText(`${Number.isFinite(count) ? count.toFixed(2) : '—'} estimated detections · ${event.lngLat.lat.toFixed(4)}, ${event.lngLat.lng.toFixed(4)} · Grid ${String(properties.grid_id || '—')} · ${String(properties.target_date || '')}`)
          .addTo(map)
      })
      map.on('click', 'manual-crc-results-circles', event => {
        const feature = event.features?.[0]
        if (!feature?.properties) return
        const p = feature.properties
        const label = 'Manual CRC Sparse · ' + String(p.horizon) + ' · ' + Number(p.hotspot_count_prediction).toFixed(3) + ' estimated detections · ' + String(p.target_date)
        new maplibregl.Popup({ closeButton: true, maxWidth: '260px' }).setLngLat(event.lngLat).setText(label).addTo(map)
      })
      map.on('mouseenter', 'manual-crc-results-circles', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'manual-crc-results-circles', () => { map.getCanvas().style.cursor = '' })
      map.on('mouseenter', 'forecast-results-circles', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'forecast-results-circles', () => { map.getCanvas().style.cursor = '' })
      setMapReady(true)
    })
    return () => {
      map.remove()
      mapRef.current = null
      setMapReady(false)
    }
  }, [])

  React.useEffect(() => {
    if (!mapReady) return
    const source = mapRef.current?.getSource('manual-scenario') as maplibregl.GeoJSONSource | undefined
    const features = temporaryHotspots.map(point => ({ type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: [point.longitude, point.latitude] as [number, number] }, properties: { id: point.id, note: point.note || 'Manual hotspot', scenario: 'persistence_assumption', horizon } }))
    source?.setData({ type: 'FeatureCollection', features })
  }, [temporaryHotspots, horizon, mapReady])

  React.useEffect(() => {
    if (!mapReady || !grid) return
    const source = mapRef.current?.getSource('forecast-results') as maplibregl.GeoJSONSource | undefined
    source?.setData(grid as unknown as Parameters<maplibregl.GeoJSONSource['setData']>[0])
  }, [grid, mapReady])

  React.useEffect(() => {
    if (!mapReady) return
    const source = mapRef.current?.getSource('manual-crc-results') as maplibregl.GeoJSONSource | undefined
    const features = (manualForecast?.predictions || []).map(item => ({ type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: [item.longitude, item.latitude] as [number, number] }, properties: { horizon: item.horizon, target_date: item.target_date, hotspot_count_prediction: item.hotspot_count_prediction, source: 'manual_crc_sparse' } }))
    source?.setData({ type: 'FeatureCollection', features })
  }, [manualForecast, mapReady])

  const runForecast = async () => {
    setGridLoading(true)
    setGridError('')
    setGrid(null)
    try {
      const params = new URLSearchParams({
        bbox: '94,-11,142,6',
        horizon,
        limit: '5000',
      })
      const response = await fetch(`${API_BASE}/api/forecast/grid?${params.toString()}`)
      if (!response.ok) {
        const detail = response.status === 404
          ? 'Snapshot forecast belum tersedia pada runtime API.'
          : response.status === 503
            ? 'Artifact forecast atau grid belum dipasang pada runtime API.'
            : `Forecast API mengembalikan HTTP ${response.status}.`
        throw new Error(detail)
      }
      const payload = await response.json() as ForecastGrid
      if (!payload.features?.length) throw new Error('Tidak ada grid eligible pada horizon ini. Grid yang tidak tercakup tetap dianggap unknown, bukan nol.')
      setGrid(payload)
      if (payload.features.length && mapRef.current) {
        const sortedValues = payload.features.map(feature => feature.properties.hotspot_count_prediction ?? 0).sort((a, b) => a - b)
        const quantile = (fraction: number) => sortedValues[Math.min(sortedValues.length - 1, Math.floor((sortedValues.length - 1) * fraction))]
        const stops = [0, quantile(0.25), quantile(0.5), quantile(0.75), quantile(0.95)].reduce<number[]>((values, value, index) => { values.push(index === 0 ? value : Math.max(value, values[index - 1] + 1e-8)); return values }, [])
        mapRef.current.setPaintProperty('forecast-results-circles', 'circle-color', ['interpolate', ['linear'], ['coalesce', ['get', 'hotspot_count_prediction'], 0], stops[0], '#2166ac', stops[1], '#67a9cf', stops[2], '#fddc6c', stops[3], '#f28e2b', stops[4], '#b2182b'])
      }
      if (payload.features.length) {
        const bounds = new maplibregl.LngLatBounds()
        payload.features.forEach(feature => bounds.extend(feature.geometry.coordinates))
        if (mapRef.current && !bounds.isEmpty()) mapRef.current.fitBounds(bounds, { padding: 42, maxZoom: 5.5, duration: 650 })
      }
    } catch (cause) {
      setGridError(cause instanceof Error ? cause.message : 'Tidak dapat memuat hasil forecast.')
    } finally {
      setGridLoading(false)
    }
  }

  const topAreas = React.useMemo(() => [...(grid?.features || [])].sort(
    (a, b) => (b.properties.hotspot_count_prediction ?? 0) - (a.properties.hotspot_count_prediction ?? 0),
  ).slice(0, 12), [grid])

  return <>
    <div className="page-heading">
      <div>
        <div className="eyebrow">CRC SPARSE <span>•</span> SPATIAL FORECAST</div>
        <h1>Forecasting</h1>
        <p>Jelajahi estimasi deteksi hotspot pada grid 5 km yang memenuhi kriteria kelengkapan data.</p>
      </div>
      <span className="unavailable-pill">RESEARCH PREVIEW ONLY</span>
    </div>

    <section className="forecast-hero-strip">
      <div><span className="landing-eyebrow">A CLEARER VIEW OF THE NEXT FEW DAYS</span><h2>Explore where model estimates are concentrated.</h2><p>Compare three forecast horizons, inspect eligible grid cells, and keep uncertainty and coverage limits visible as you explore.</p></div>
      <div className="forecast-tree-mark" aria-hidden="true">♣</div>
    </section>
    <section className="panel forecast-intro">
      <div className="forecast-symbol">⌁</div>
      <div>
        <h2>{loading ? 'Memeriksa snapshot forecast…' : error ? 'Status forecast tidak tersedia' : readiness?.forecast_available ? 'Snapshot forecast tersedia' : 'Snapshot forecast belum tersedia'}</h2>
        <p>{readiness?.message || 'Readiness endpoint belum mengembalikan status snapshot.'}</p>
      </div>
      <span className="unavailable-pill">{loading ? 'CHECKING' : readiness?.status?.toUpperCase() || 'PENDING'}</span>
    </section>
    {error && <section className="panel catalog-error forecast-error"><span>{error}</span><button onClick={onRetry}>Retry</button></section>}

    <div className="horizon-grid">
      {(readiness?.horizons || ['T+1', 'T+3', 'T+7'].map(value => ({ horizon: value, status: 'pending', supported: false, snapshot_available: false }))).map(item => (
        <div key={item.horizon} className="panel horizon">
          <span className="horizon-label">FORECAST HORIZON</span>
          <b>{item.horizon}</b>
          <span className="pending-label">◷ &nbsp; {item.status}</span>
          <small>{item.supported && item.snapshot_available ? 'Research preview available' : 'Pending · no snapshot'}</small>
        </div>
      ))}
    </div>

    {temporaryHotspots.length > 0 && <section className="panel manual-scenario-panel"><div className="panel-head"><div><h2>Temporary hotspot scenario</h2><p>{temporaryHotspots.length} user-entered observation(s) are projected into the selected horizon under a simple persistence assumption.</p></div><span className="source-status">SESSION ONLY</span></div><div className="manual-scenario-summary"><strong>{temporaryHotspots.length} <small>input points</small></strong><strong>{horizon} <small>scenario horizon</small></strong><strong>{temporaryHotspots.filter(point => point.status === "verified").length} <small>marked verified by user</small></strong></div><p className="catalog-footnote">Purple markers represent the same user-entered coordinates carried forward as a persistence scenario. This is not a CRC Sparse inference, fire-spread simulation, risk probability, or independently verified forecast. Environmental fields are retained as scenario context only; they do not modify the published model output.</p></section>}
    <section className="panel forecast-run-panel">
      <div className="forecast-run-head">
        <div>
          <h2>Jalankan tampilan forecast</h2>
          <p>Memuat snapshot CRC Sparse yang sudah dihasilkan oleh workflow; tidak menjalankan training ulang di API.</p>
        </div>
        <span className="source-status">PRECOMPUTED SNAPSHOT</span>
      </div>
      <div className="forecast-controls">
        <label>Horizon
          <select value={horizon} onChange={event => { setHorizon(event.target.value as ForecastHorizon); setGrid(null); setGridError('') }}>
            <option value="T+1">T+1 · 1 hari</option>
            <option value="T+3">T+3 · 3 hari</option>
            <option value="T+7">T+7 · 7 hari</option>
          </select>
        </label>
        <button type="button" className="forecast-run-button" onClick={runForecast} disabled={!readiness?.forecast_available || gridLoading}>
          {gridLoading ? 'Memuat forecast…' : 'Run Forecast'}
        </button>
        {grid && <span className="forecast-result-meta">{grid.feature_count.toLocaleString()} grid · {grid.horizon} · origin {grid.origin_date || '—'}</span>}
      </div>
      {gridError && <div className="catalog-message catalog-error">{gridError}</div>}
      {!readiness?.forecast_available && <div className="catalog-footnote">Snapshot belum terpasang pada runtime API. Artifact GitHub Actions tidak otomatis tersedia untuk backend.</div>}
    </section>

    <ManualCrcUpload onResult={setManualForecast} />

    <section className="forecast-workspace-grid">
      <div className="panel forecast-map-panel">
        <div className="panel-head">
          <div><h2>Peta estimasi hotspot</h2><p>Titik menunjukkan centroid grid 5 km; warna menunjukkan estimasi jumlah deteksi FIRMS.</p></div>
          <span className="source-status">{grid ? grid.horizon : 'BELUM DIMUAT'}</span>
        </div>
        <div className="forecast-map-canvas"><div ref={mapNode} className="maplibre-mount" /></div>
        <div className="map-legend"><i className="forecast-legend" /> Nasional CRC Sparse · rendah ke tinggi {manualForecast?.predictions.length ? <><i style={{display:'inline-block',width:10,height:10,borderRadius:'50%',background:'#2477c8',marginLeft:12}} /> Manual CRC Sparse</> : null}<span className="forecast-map-count">{grid?.feature_count ?? 0} national grids · {manualForecast?.predictions.length ?? 0} manual horizons</span></div>
        <div className="catalog-footnote">Hanya grid yang lolos pemeriksaan kelengkapan data ditampilkan. Area tanpa titik adalah unknown, bukan nol aktivitas.</div>
      </div>
      <aside className="panel forecast-areas-panel">
        <div className="panel-head"><div><h2>Area dengan estimasi tertinggi</h2><p>Urutan berdasarkan jumlah deteksi yang diprediksi.</p></div></div>
        {!grid && temporaryHotspots.length === 0 && <div className="catalog-message">Pilih horizon lalu klik Run Forecast atau tambahkan hotspot manual dari halaman Forest Fire Map.</div>}{temporaryHotspots.length > 0 && <div className="forecast-area-list">{temporaryHotspots.map((point,index) => <div className="forecast-area-row manual-scenario-row" key={point.id}><span className="forecast-area-rank">M{index+1}</span><span className="forecast-area-main"><b>{point.note || "Manual hotspot"}</b><small>{point.latitude.toFixed(4)}, {point.longitude.toFixed(4)} · persistence assumption · {horizon}</small></span><strong>SESSION</strong></div>)}</div>}
        {grid && topAreas.length > 0 && <div className="forecast-area-list">{topAreas.map((feature, index) => {
          const [longitude, latitude] = feature.geometry.coordinates
          const value = feature.properties.hotspot_count_prediction ?? 0
          return <button type="button" className="forecast-area-row" key={feature.properties.grid_id || index} onClick={() => mapRef.current?.flyTo({ center: [longitude, latitude], zoom: 7, duration: 550 })}>
            <span className="forecast-area-rank">{String(index + 1).padStart(2, '0')}</span>
            <span className="forecast-area-main"><b>{latitude.toFixed(3)}°, {longitude.toFixed(3)}°</b><small>Grid {feature.properties.grid_id || '—'} · target {feature.properties.target_date || '—'}</small></span>
            <strong>{value.toFixed(2)}</strong>
          </button>
        })}</div>}
        {grid && <div className="catalog-footnote">Nilai CRC Sparse adalah estimasi jumlah deteksi anomali termal VIIRS, bukan jumlah kebakaran terkonfirmasi atau probabilitas risiko. Marker manual ditampilkan terpisah sebagai skenario persistensi.</div>}
      </aside>
    </section>

    <section className="panel forecast-readiness">
      <div className="panel-head"><div><h2>Publication readiness</h2><p>Snapshot dan batasan penggunaan saat ini.</p></div><span className="source-status">RESEARCH PREVIEW</span></div>
      <div className="readiness-row"><span>Snapshot</span><b>{readiness?.latest_snapshot ? `Available · ${(readiness.latest_snapshot.grid_count ?? 0).toLocaleString()} grid cells` : 'Not generated'}</b></div>
      <div className="readiness-row"><span>Forecast origin</span><b>{readiness?.latest_snapshot?.origin_date || '—'}</b></div>
      <div className="readiness-row"><span>Spatial validation</span><b>{readiness?.spatial_validation_complete ? 'Complete' : 'Not independently reviewed'}</b></div>
      <div className="readiness-row"><span>Generation mode</span><b>{readiness?.generation_mode?.replaceAll('_', ' ') || 'National preview'}</b></div>
      <div className="forecast-blockers"><b>Current blockers</b><ul>{(readiness?.blockers || ['No forecast snapshot is available.']).map((blocker, index) => <li key={index}>{blocker}</li>)}</ul></div>
    </section>

    {readiness?.evaluation?.length ? <section className="panel forecast-readiness">
      <div className="panel-head"><div><h2>Chronological holdout evaluation</h2><p>Forecast estimates compared with persistence on eligible grid cells.</p></div><span className="source-status">RETROSPECTIVE</span></div>
      <div className="table-wrap"><table><thead><tr><th>HORIZON</th><th>GRID CELLS</th><th>CRC MAE</th><th>PERSISTENCE MAE</th><th>MAE IMPROVEMENT</th></tr></thead>
        <tbody>{readiness.evaluation.map(item => <tr key={item.horizon}><td>{item.horizon}</td><td>{item.n_grid_cells.toLocaleString()}</td><td>{item.mae.toFixed(3)}</td><td>{item.persistence_mae.toFixed(3)}</td><td>{item.mae_improvement_vs_persistence_pct == null ? '—' : `${item.mae_improvement_vs_persistence_pct.toFixed(1)}%`}</td></tr>)}</tbody>
      </table></div>
    </section> : null}

    <section className="panel note-panel"><span className="note-icon">ⓘ</span><div><b>Research preview · not operational</b><p>Model menaksir jumlah deteksi anomali termal FIRMS VIIRS. Hasil retrospektif tidak membuktikan kemampuan operasional, mengonfirmasi kebakaran, atau menghasilkan probabilitas kebakaran.</p></div></section>
  </>
}
