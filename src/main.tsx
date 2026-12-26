import React from 'react'
import { createRoot } from 'react-dom/client'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import './style.css'
import { Landing } from './Landing'
import { ForecastingWorkspace } from './ForecastingWorkspace'
import { WhatIfMap } from './WhatIfMap'

type Tab = 'Forest Fire Map' | 'Forecasting' | 'Forecast Insights' | 'About'

type DataSource = {
  name: string
  status: string
  source?: string | null
  product_version?: string | null
  path?: string | null
  temporal_coverage?: string | null
  spatial_resolution?: string | null
  record_count?: number | null
  caveats?: string | null
}
type DataSourcesPayload = { status: string; provenance_file: string; sources: DataSource[] }
type FirmsFeature = { type: 'Feature'; geometry: { type: 'Point'; coordinates: [number, number] }; properties: { acq_date: string; acq_time: string; satellite: string; confidence: string | null; frp: number | null; daynight: string | null; record_type: string } }
type FirmsPayload = { type: 'FeatureCollection'; status: string; is_confirmed_fire: false; sensors: Record<string, number>; feature_count: number; coverage_note: string; features: FirmsFeature[] }
type FirmsInsights = { status: string; total_detections: number; dates_with_records: string[]; daily: { date: string; detections: number; noaa20: number; noaa21: number; mean_frp_mw: number | null }[]; daynight: { D: number; N: number; unknown: number }; mean_frp_mw: number | null; coverage_note: string }
type SpatialGridProperties = { grid_id: string; grid_col: number; grid_row: number; cell_size_m: number; cell_area_km2: number; land_fraction: number; centroid_lon: number; centroid_lat: number }
type SpatialCellPanel = { status: string; grid_id: string; date: string; record: Record<string, unknown>; semantics: Record<string, string>; source_notes: Record<string, string> }
type SpatialReadiness = {
  status: string; available: boolean; grid_available: boolean; panel_available: boolean
  grid_cells: number | null; date_range: string[] | null; months_available: string[]
  expected_months: number; static_features: { peatland: boolean | null; worldcover: boolean | null }
  map_layer_available: boolean; message: string; limitations: string[]
}
type ForecastReadiness = { status: string; forecast_available: boolean; operational?: boolean; generation_mode: string; latest_snapshot: null | { id?: string; created_at?: string; model_version?: string; origin_date?: string; grid_count?: number; prediction_count?: number }; spatial_validation_complete: boolean; horizons: { horizon: string; status: string; supported: boolean; snapshot_available: boolean }[]; blockers: string[]; message: string; evaluation?: { horizon: string; n_grid_date_samples: number; n_grid_cells: number; mae: number; rmse: number; persistence_mae: number; persistence_rmse: number; mae_improvement_vs_persistence_pct: number | null }[]; limitations?: string[] }
type ProvinceBoundary = { type: 'Feature'; properties: Record<string, unknown>; geometry: { type: 'Polygon' | 'MultiPolygon'; coordinates: any } }
type ProvinceBoundaries = { type: 'FeatureCollection'; features: ProvinceBoundary[] }
function pointInRing(point: [number, number], ring: number[][]) {
  const [x, y] = point
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j]
    const intersects = ((yi > y) !== (yj > y)) && (x < ((xj - xi) * (y - yi)) / ((yj - yi) || Number.EPSILON) + xi)
    if (intersects) inside = !inside
  }
  return inside
}
function pointInProvince(point: [number, number], feature: ProvinceBoundary) {
  const polygons = feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates
  return polygons.some((polygon: number[][][]) => pointInRing(point, polygon[0]) && !polygon.slice(1).some((hole: number[][]) => pointInRing(point, hole)))
}
function provinceBounds(feature: ProvinceBoundary) {
  const bounds = new maplibregl.LngLatBounds()
  const polygons = feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates
  polygons.forEach((polygon: number[][][]) => polygon.forEach((ring: number[][]) => ring.forEach(([lng, lat]) => bounds.extend([lng, lat]))))
  return bounds
}
function sourceStatusLabel(status: string) {
  return status.replaceAll('_', ' ')
}
const nav: { name: Tab; icon: string }[] = [
  { name: 'Forest Fire Map', icon: '◉' }, { name: 'Forecasting', icon: '⌁' }, { name: 'Forecast Insights', icon: '▥' }, { name: 'About', icon: 'ⓘ' },
]
function App() {
  const [started, setStarted] = React.useState(false)
  const [tab, setTab] = React.useState<Tab>('Forest Fire Map')
  const [dataSources, setDataSources] = React.useState<DataSource[]>([])
  const [sourcesLoading, setSourcesLoading] = React.useState(false)
  const [sourcesError, setSourcesError] = React.useState('')
  const [sourcesLoaded, setSourcesLoaded] = React.useState(false)
  const [sourcesRetry, setSourcesRetry] = React.useState(0)
  const [firmsData, setFirmsData] = React.useState<FirmsPayload | null>(null)
  const [provinceBoundaries, setProvinceBoundaries] = React.useState<ProvinceBoundaries | null>(null)
  const [provinceBoundaryError, setProvinceBoundaryError] = React.useState('')
  const [selectedProvince, setSelectedProvince] = React.useState('')
  const [selectedHotspot, setSelectedHotspot] = React.useState<FirmsFeature | null>(null)
  const [temporaryHotspots, setTemporaryHotspots] = React.useState<{ id: string; latitude: number; longitude: number; note: string; recordedAt: string; source: string; confidence: string; frp: number | null; brightness: number | null; airTemperature: number | null; humidity: number | null; windSpeed: number | null; windDirection: number | null; rainfall24h: number | null; landCover: string; status: string }[]>([])
  const [manualLatitude, setManualLatitude] = React.useState('')
  const [manualLongitude, setManualLongitude] = React.useState('')
  const [manualNote, setManualNote] = React.useState('')
  const [manualRecordedAt, setManualRecordedAt] = React.useState('')
  const [manualSource, setManualSource] = React.useState('field_observation')
  const [manualConfidence, setManualConfidence] = React.useState('medium')
  const [manualFrp, setManualFrp] = React.useState('')
  const [manualBrightness, setManualBrightness] = React.useState('')
  const [manualAirTemperature, setManualAirTemperature] = React.useState('')
  const [manualHumidity, setManualHumidity] = React.useState('')
  const [manualWindSpeed, setManualWindSpeed] = React.useState('')
  const [manualWindDirection, setManualWindDirection] = React.useState('')
  const [manualRainfall, setManualRainfall] = React.useState('')
  const [manualLandCover, setManualLandCover] = React.useState('unknown')
  const [manualStatus, setManualStatus] = React.useState('unverified')
  const [manualPointError, setManualPointError] = React.useState('')
  const [whatIf, setWhatIf] = React.useState({ rainfall: 20, temperature: 32, humidity: 55, windSpeed: 15, windDirection: 180, fuelDryness: 60, duration: 24, additional: 5 })
  const [whatIfLatitude, setWhatIfLatitude] = React.useState('−8.198985'.replace('−', '-'))
  const [whatIfLongitude, setWhatIfLongitude] = React.useState('138.543013')
  const [whatIfStartDate, setWhatIfStartDate] = React.useState('2026-01-01')
  const [whatIfEndDate, setWhatIfEndDate] = React.useState('2026-12-17')
  const [whatIfBusy, setWhatIfBusy] = React.useState(false)
  const [whatIfError, setWhatIfError] = React.useState('')
  const [whatIfResult, setWhatIfResult] = React.useState<{grid_id:string;centroid_lat:number;centroid_lon:number;date_range:string[];training_rows:number;actual_final_day_inputs:{temperature_c:number;rainfall_mm:number};scenario_final_day_inputs:{temperature_c:number;rainfall_mm:number};comparison:{horizon:string;target_date:string;baseline_prediction:number;scenario_prediction:number;absolute_change:number}[];limitations:string[]}|null>(null)
  const runWhatIf = async () => {
    setWhatIfBusy(true); setWhatIfError(''); setWhatIfResult(null)
    try {
      const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
      const response = await fetch(apiBase + '/api/forecast/what-if', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ latitude: Number(whatIfLatitude), longitude: Number(whatIfLongitude), start_date: whatIfStartDate, end_date: whatIfEndDate, temperature_c: whatIf.temperature, rainfall_mm: whatIf.rainfall }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'What-if CRC API HTTP ' + response.status)
      setWhatIfResult(payload)
    } catch (cause) {
      setWhatIfError(cause instanceof Error ? cause.message : 'Gagal menjalankan baseline dan scenario CRC.')
    } finally { setWhatIfBusy(false) }
  }
  const [firmsLoading, setFirmsLoading] = React.useState(false)
  const [firmsError, setFirmsError] = React.useState('')
  const [firmsStartDate, setFirmsStartDate] = React.useState('2026-12-19')
  const [firmsEndDate, setFirmsEndDate] = React.useState('2026-12-23')
  const [firmsSatellite, setFirmsSatellite] = React.useState('ALL')
  const [firmsConfidence, setFirmsConfidence] = React.useState('ALL')
  const [firmsMinFrp, setFirmsMinFrp] = React.useState('0')
  const [firmsRetry, setFirmsRetry] = React.useState(0)
  const [firmsTablePage, setFirmsTablePage] = React.useState(0)
  const [firmsInsights, setFirmsInsights] = React.useState<FirmsInsights | null>(null)
  const [insightsLoading, setInsightsLoading] = React.useState(false)
  const [insightsError, setInsightsError] = React.useState('')
  const [insightsRetry, setInsightsRetry] = React.useState(0)
  const [spatialReadiness, setSpatialReadiness] = React.useState<SpatialReadiness | null>(null)
  const [spatialLoading, setSpatialLoading] = React.useState(false)
  const [spatialError, setSpatialError] = React.useState('')
  const [spatialRetry, setSpatialRetry] = React.useState(0)
  const [spatialGridStatus, setSpatialGridStatus] = React.useState('Zoom in to load 5 km grid cells.')
  const [spatialGridCount, setSpatialGridCount] = React.useState(0)
  const [selectedSpatialCell, setSelectedSpatialCell] = React.useState<SpatialGridProperties | null>(null)
  const [selectedSpatialPanel, setSelectedSpatialPanel] = React.useState<SpatialCellPanel | null>(null)
  const [spatialCellDate, setSpatialCellDate] = React.useState('')
  const [spatialCellLoading, setSpatialCellLoading] = React.useState(false)
  const [spatialCellError, setSpatialCellError] = React.useState('')
  const [forecastReadiness, setForecastReadiness] = React.useState<ForecastReadiness | null>(null)
  const [forecastLoading, setForecastLoading] = React.useState(false)
  const [forecastError, setForecastError] = React.useState('')
  const [forecastRetry, setForecastRetry] = React.useState(0)
  const [forecastMapEnabled, setForecastMapEnabled] = React.useState(false)
  const [forecastMapHorizon, setForecastMapHorizon] = React.useState<'T+1' | 'T+3' | 'T+7'>('T+1')
  const [forecastMapStatus, setForecastMapStatus] = React.useState('Forecast overlay is off.')
  const visibleFirmsFeatures = React.useMemo(() => (firmsData?.features || []).filter(feature => {
    const confidence = (feature.properties.confidence || '').toUpperCase()
    const confidenceMatch = firmsConfidence === 'ALL' || (firmsConfidence === 'UNKNOWN' ? !confidence : confidence === firmsConfidence)
    const minFrp = Number(firmsMinFrp) || 0
    const frpMatch = minFrp <= 0 || (feature.properties.frp != null && feature.properties.frp >= minFrp)
    const dateMatch = feature.properties.acq_date >= firmsStartDate && feature.properties.acq_date <= firmsEndDate
    const satelliteMatch = firmsSatellite === 'ALL' || feature.properties.satellite === firmsSatellite
    return confidenceMatch && frpMatch && dateMatch && satelliteMatch
  }), [firmsData, firmsConfidence, firmsMinFrp, firmsStartDate, firmsEndDate, firmsSatellite])
  const selectedProvinceDetections = React.useMemo(() => {
    if (!selectedProvince || !provinceBoundaries) return [] as FirmsFeature[]
    const boundary = provinceBoundaries.features.find(feature => String(feature.properties.shapeName || feature.properties.shapeName_1 || feature.properties.name || 'Unknown province') === selectedProvince)
    return boundary ? visibleFirmsFeatures.filter(detection => pointInProvince(detection.geometry.coordinates, boundary)) : []
  }, [selectedProvince, provinceBoundaries, visibleFirmsFeatures])
  const selectedProvinceSensors = React.useMemo(() => ({
    noaa20: selectedProvinceDetections.filter(item => item.properties.satellite === 'NOAA-20').length,
    noaa21: selectedProvinceDetections.filter(item => item.properties.satellite === 'NOAA-21').length,
  }), [selectedProvinceDetections])
  const recentProvinceDetections = React.useMemo(() => [...selectedProvinceDetections].sort((a, b) =>
    b.properties.acq_date.localeCompare(a.properties.acq_date) ||
    b.properties.acq_time.padStart(4, '0').localeCompare(a.properties.acq_time.padStart(4, '0'))
  ).slice(0, 10), [selectedProvinceDetections])
  const firmsTableFeatures = React.useMemo(() => [...(selectedProvince ? selectedProvinceDetections : visibleFirmsFeatures)].sort((a, b) =>
    b.properties.acq_date.localeCompare(a.properties.acq_date) ||
    b.properties.acq_time.padStart(4, '0').localeCompare(a.properties.acq_time.padStart(4, '0'))
  ), [selectedProvince, selectedProvinceDetections, visibleFirmsFeatures])
  const firmsTablePageSize = 20
  const firmsTablePageCount = Math.max(1, Math.ceil(firmsTableFeatures.length / firmsTablePageSize))
  const safeFirmsTablePage = Math.min(firmsTablePage, firmsTablePageCount - 1)
  const firmsTablePageItems = firmsTableFeatures.slice(safeFirmsTablePage * firmsTablePageSize, (safeFirmsTablePage + 1) * firmsTablePageSize)
  const locateFirm = (feature: FirmsFeature) => {
    setSelectedHotspot(feature)
    mapRef.current?.flyTo({ center: feature.geometry.coordinates, zoom: Math.max(mapRef.current?.getZoom() || 0, 5.5), duration: 650 })
  }
  const isSameFirm = (a: FirmsFeature | null, b: FirmsFeature) => !!a &&
    a.properties.acq_date === b.properties.acq_date &&
    a.properties.acq_time === b.properties.acq_time &&
    a.properties.satellite === b.properties.satellite &&
    a.geometry.coordinates[0] === b.geometry.coordinates[0] &&
    a.geometry.coordinates[1] === b.geometry.coordinates[1]
  React.useEffect(() => { setFirmsTablePage(0) }, [selectedProvince, firmsStartDate, firmsEndDate, firmsSatellite, firmsConfidence, firmsMinFrp])
  React.useEffect(() => { if (firmsTablePage !== safeFirmsTablePage) setFirmsTablePage(safeFirmsTablePage) }, [firmsTablePage, safeFirmsTablePage])
  React.useEffect(() => {
    if (!selectedHotspot) return
    const selectedIndex = firmsTableFeatures.findIndex(feature => isSameFirm(selectedHotspot, feature))
    if (selectedIndex >= 0) setFirmsTablePage(Math.floor(selectedIndex / firmsTablePageSize))
  }, [selectedHotspot, firmsTableFeatures])
  const provinceCounts = React.useMemo(() => {
    if (!provinceBoundaries) return [] as { name: string; count: number }[]
    const counts = provinceBoundaries.features.map(feature => {
      const name = String(feature.properties.shapeName || feature.properties.shapeName_1 || feature.properties.name || 'Unknown province')
      const count = visibleFirmsFeatures.filter(detection => pointInProvince(detection.geometry.coordinates, feature)).length
      return { name, count }
    })
    return counts.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
  }, [provinceBoundaries, visibleFirmsFeatures])
    React.useEffect(() => {
    let active = true
    fetch('https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IDN/ADM1/geoBoundaries-IDN-ADM1_simplified.geojson')
      .then(response => { if (!response.ok) throw new Error(`Boundary source returned HTTP ${response.status}`); return response.json() as Promise<ProvinceBoundaries> })
      .then(payload => { if (active) setProvinceBoundaries(payload) })
      .catch(error => { if (active) setProvinceBoundaryError(error instanceof Error ? error.message : 'Province boundaries could not be loaded') })
    return () => { active = false }
  }, [])
  React.useEffect(() => {
    if (!selectedHotspot) return
    const stillVisible = visibleFirmsFeatures.some(feature => feature.properties.acq_date === selectedHotspot.properties.acq_date && feature.properties.acq_time === selectedHotspot.properties.acq_time && feature.properties.satellite === selectedHotspot.properties.satellite && feature.geometry.coordinates[0] === selectedHotspot.geometry.coordinates[0] && feature.geometry.coordinates[1] === selectedHotspot.geometry.coordinates[1])
    if (!stillVisible) setSelectedHotspot(null)
  }, [visibleFirmsFeatures, selectedHotspot])
  React.useEffect(() => {
    if (!started || tab !== 'Forest Fire Map') return
    let active = true
    setSpatialLoading(true)
    setSpatialError('')
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
    fetch(apiBase + '/api/spatial/readiness')
      .then(response => {
        if (!response.ok) throw new Error('API returned HTTP ' + response.status)
        return response.json() as Promise<SpatialReadiness>
      })
      .then(payload => { if (active) { setSpatialReadiness(payload); setSpatialCellDate(current => current || payload.date_range?.[1] || '') } })
      .catch(error => { if (active) setSpatialError(error instanceof Error ? error.message : 'Unable to load spatial dataset readiness.') })
      .finally(() => { if (active) setSpatialLoading(false) })
    return () => { active = false }
  }, [started, tab, spatialRetry])
  React.useEffect(() => {
    if (!selectedSpatialCell) {
      setSelectedSpatialPanel(null)
      setSpatialCellError('')
      setSpatialCellLoading(false)
      return
    }
    let active = true
    setSpatialCellLoading(true)
    setSpatialCellError('')
    setSelectedSpatialPanel(null)
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
    const dateQuery = spatialCellDate ? `?date=${encodeURIComponent(spatialCellDate)}` : ''
    fetch(`${apiBase}/api/spatial/cell/${encodeURIComponent(selectedSpatialCell.grid_id)}${dateQuery}`)
      .then(response => {
        if (!response.ok) throw new Error(response.status === 503 ? 'Daily grid panel is not installed in this API runtime.' : `Cell detail API returned HTTP ${response.status}`)
        return response.json() as Promise<SpatialCellPanel>
      })
      .then(payload => { if (active) setSelectedSpatialPanel(payload) })
      .catch(error => { if (active) setSpatialCellError(error instanceof Error ? error.message : 'Unable to load daily grid attributes.') })
      .finally(() => { if (active) setSpatialCellLoading(false) })
    return () => { active = false }
  }, [selectedSpatialCell, spatialCellDate])
  React.useEffect(() => {
    if (!started || (tab !== 'Forecasting' && tab !== 'Forest Fire Map')) return
    let active = true
    setForecastLoading(true)
    setForecastError('')
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
    fetch(`${apiBase}/api/forecast/readiness`)
      .then(response => {
        if (!response.ok) throw new Error(`API returned HTTP ${response.status}`)
        return response.json() as Promise<ForecastReadiness>
      })
      .then(payload => { if (active) setForecastReadiness(payload) })
      .catch(error => { if (active) setForecastError(error instanceof Error ? error.message : 'Unable to load forecast readiness.') })
      .finally(() => { if (active) setForecastLoading(false) })
    return () => { active = false }
  }, [started, tab, forecastRetry])

  React.useEffect(() => {
    if (!started || tab !== 'Forest Fire Map') return
    let active = true
    setFirmsLoading(true)
    setFirmsError('')
    setSelectedHotspot(null)
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
    const params = new URLSearchParams({ start_date: firmsStartDate, end_date: firmsEndDate, satellite: firmsSatellite })
    fetch(`${apiBase}/api/observations/firms?${params.toString()}`)
      .then(response => {
        if (!response.ok) throw new Error(`API returned HTTP ${response.status}`)
        return response.json() as Promise<FirmsPayload>
      })
      .then(payload => { if (active) setFirmsData(payload) })
      .catch(error => { if (active) setFirmsError(error instanceof Error ? error.message : 'Unable to load FIRMS sample.') })
      .finally(() => { if (active) setFirmsLoading(false) })
    return () => { active = false }
  }, [started, tab, firmsStartDate, firmsEndDate, firmsSatellite, firmsRetry])
  React.useEffect(() => {
    if (!started || tab !== 'Forecast Insights') return
    let active = true
    setInsightsLoading(true)
    setInsightsError('')
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
    fetch(`${apiBase}/api/insights/firms`)
      .then(response => {
        if (!response.ok) throw new Error(`API returned HTTP ${response.status}`)
        return response.json() as Promise<FirmsInsights>
      })
      .then(payload => { if (active) setFirmsInsights(payload) })
      .catch(error => { if (active) setInsightsError(error instanceof Error ? error.message : 'Unable to load FIRMS insights.') })
      .finally(() => { if (active) setInsightsLoading(false) })
    return () => { active = false }
  }, [started, tab, insightsRetry])
  React.useEffect(() => {
    if (!started || tab !== 'About' || sourcesLoaded) return
    let active = true
    setSourcesLoading(true)
    const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
    fetch(`${apiBase}/api/data/sources`)
      .then(response => {
        if (!response.ok) throw new Error(`API returned HTTP ${response.status}`)
        return response.json() as Promise<DataSourcesPayload>
      })
      .then(payload => {
        if (!active) return
        setDataSources(payload.sources || [])
        setSourcesLoaded(true)
        setSourcesError('')
      })
      .catch(error => {
        if (!active) return
        setSourcesError(error instanceof Error ? error.message : 'Unable to load the source catalog.')
      })
      .finally(() => { if (active) setSourcesLoading(false) })
    return () => { active = false }
  }, [started, tab, sourcesLoaded, sourcesRetry])
  const [menu, setMenu] = React.useState(false)
  const mapNode = React.useRef<HTMLDivElement>(null)
  const mapRef = React.useRef<maplibregl.Map | null>(null)
  React.useEffect(() => {
    if (tab !== 'Forest Fire Map' || !mapNode.current || mapRef.current) return
    let fallbackApplied = false
    const fallbackStyle: maplibregl.StyleSpecification = { version: 8, sources: {}, layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e8efe9' } }] }
    const map = new maplibregl.Map({ container: mapNode.current, style: 'https://tiles.openfreemap.org/styles/liberty', center: [117, -2], zoom: 3.1 })
    mapRef.current = map
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.on('error', () => { if (!fallbackApplied) { fallbackApplied = true; map.setStyle(fallbackStyle) } })
    map.on('load', () => {
      map.addSource('spatial-grid', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'spatial-grid-fill', type: 'fill', source: 'spatial-grid', paint: { 'fill-color': '#d49a55', 'fill-opacity': 0 } })
      map.addLayer({ id: 'spatial-grid-outline', type: 'line', source: 'spatial-grid', paint: { 'line-color': '#a96d32', 'line-width': ['interpolate', ['linear'], ['zoom'], 4, 0.35, 8, 1.1], 'line-opacity': 0 } })
      map.addSource('forecast-grid', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'forecast-grid-circles', type: 'circle', source: 'forecast-grid', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, 3, 5, 5, 8, 7], 'circle-color': ['interpolate', ['linear'], ['coalesce', ['get', 'hotspot_count_prediction'], 0], 0, '#dce8dc', 1, '#e9c46a', 5, '#e58b4a', 20, '#b84432'], 'circle-opacity': 0.88, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1.1 } })
      map.addSource('firms-detections', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addSource('province-boundaries', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'province-boundary-fill', type: 'fill', source: 'province-boundaries', paint: { 'fill-color': '#779b82', 'fill-opacity': 0.035 } })
      map.addLayer({ id: 'province-boundary-lines', type: 'line', source: 'province-boundaries', paint: { 'line-color': '#6e8975', 'line-width': 0.8, 'line-opacity': 0.7 } })
      map.addLayer({ id: 'firms-detection-circles', type: 'circle', source: 'firms-detections', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3, 7, 6],
        'circle-color': ['match', ['get', 'satellite'], 'NOAA-20', '#d97745', 'NOAA-21', '#347e91', '#8b765b'],
        'circle-opacity': 0.82, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 0.7
      } })
      map.addSource('temporary-hotspots', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'temporary-hotspot-circles', type: 'circle', source: 'temporary-hotspots', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 5, 7, 9], 'circle-color': '#8b5cf6', 'circle-opacity': 0.95, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1.8 } })
      map.on('click', 'temporary-hotspot-circles', event => {
        const feature = event.features?.[0]
        if (!feature?.properties?.id) return
        new maplibregl.Popup({ closeButton: true }).setLngLat(event.lngLat).setText('Temporary demo point · ' + String(feature.properties.note || 'User input')).addTo(map)
      })
      map.on('mouseenter', 'temporary-hotspot-circles', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'temporary-hotspot-circles', () => { map.getCanvas().style.cursor = '' })
      map.on('click', 'spatial-grid-fill', event => {
        const feature = event.features?.[0]
        if (!feature?.properties) return
        setSelectedSpatialCell({
          grid_id: String(feature.properties.grid_id || ''),
          grid_col: Number(feature.properties.grid_col),
          grid_row: Number(feature.properties.grid_row),
          cell_size_m: Number(feature.properties.cell_size_m),
          cell_area_km2: Number(feature.properties.cell_area_km2),
          land_fraction: Number(feature.properties.land_fraction),
          centroid_lon: Number(feature.properties.centroid_lon),
          centroid_lat: Number(feature.properties.centroid_lat),
        })
      })
      map.on('click', 'forecast-grid-circles', event => {
        const feature = event.features?.[0]
        if (!feature?.properties) return
        setSelectedSpatialCell({
          grid_id: String(feature.properties.grid_id || ''),
          grid_col: Number(feature.properties.grid_col),
          grid_row: Number(feature.properties.grid_row),
          cell_size_m: Number(feature.properties.cell_size_m),
          cell_area_km2: Number(feature.properties.cell_area_km2),
          land_fraction: Number(feature.properties.land_fraction),
          centroid_lon: Number(feature.properties.centroid_lon),
          centroid_lat: Number(feature.properties.centroid_lat),
        })
      })
      map.on('mouseenter', 'forecast-grid-circles', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'forecast-grid-circles', () => { map.getCanvas().style.cursor = '' })
      map.on('mouseenter', 'spatial-grid-fill', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'spatial-grid-fill', () => { map.getCanvas().style.cursor = '' })
      let spatialGridRequest = 0
      const loadSpatialGrid = async () => {
        const requestId = ++spatialGridRequest
        if (map.getZoom() < 4) {
          const source = map.getSource('spatial-grid') as maplibregl.GeoJSONSource | undefined
          source?.setData({ type: 'FeatureCollection', features: [] })
          setSpatialGridCount(0)
          setSpatialGridStatus('Zoom in to at least level 4 to inspect 5 km grid cells.')
          return
        }
        const bounds = map.getBounds()
        const bbox = [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()].join(',')
        setSpatialGridStatus('Loading grid cells for the current map view…')
        try {
          const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
          const response = await fetch(`${apiBase}/api/spatial/grid?bbox=${encodeURIComponent(bbox)}&limit=1800`)
          if (!response.ok) throw new Error(`Spatial grid API returned ${response.status}`)
          const payload = await response.json()
          if (requestId !== spatialGridRequest) return
          const source = map.getSource('spatial-grid') as maplibregl.GeoJSONSource | undefined
          if (source) source.setData(payload)
          setSpatialGridCount(payload.feature_count || 0)
          setSpatialGridStatus(payload.truncated ? 'Showing the first 1,800 cells in this view. Zoom in further for a more detailed view.' : `${payload.feature_count || 0} grid cells in the current view.`)
        } catch (error) {
          if (requestId === spatialGridRequest) setSpatialGridStatus(error instanceof Error ? error.message : 'Unable to load spatial grid.')
        }
      }
      map.on('moveend', loadSpatialGrid)
      map.on('click', 'province-boundary-fill', event => {
        const feature = event.features?.[0]
        if (!feature) return
        const name = String(feature.properties?.shapeName || feature.properties?.shapeName_1 || feature.properties?.name || '')
        if (name) setSelectedProvince(name)
      })
      map.on('mouseenter', 'province-boundary-fill', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'province-boundary-fill', () => { map.getCanvas().style.cursor = '' })
      map.on('click', 'firms-detection-circles', event => {
        const feature = event.features?.[0]
        if (!feature || feature.geometry.type !== 'Point') return
        setSelectedHotspot({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: feature.geometry.coordinates as [number, number] },
          properties: feature.properties as FirmsFeature['properties'],
        })
        map.flyTo({ center: feature.geometry.coordinates as [number, number], zoom: Math.max(map.getZoom(), 5.5), duration: 650 })
      })
      map.on('mouseenter', 'firms-detection-circles', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'firms-detection-circles', () => { map.getCanvas().style.cursor = '' })
    })
    return () => { map.remove(); mapRef.current = null }
  }, [tab, started])
  React.useEffect(() => {
    const map = mapRef.current
    if (!started || tab !== 'Forest Fire Map' || !map) return
    let active = true
    let requestId = 0
    const source = () => map.getSource('forecast-grid') as maplibregl.GeoJSONSource | undefined
    const clear = (message: string) => { source()?.setData({ type: 'FeatureCollection', features: [] }); setForecastMapStatus(message) }
    if (!forecastMapEnabled) { clear('Forecast overlay is off.'); return }
    if (!forecastReadiness?.forecast_available) { clear('No forecast model snapshot is available in this runtime.'); return }
    const loadForecast = async () => {
      const currentRequest = ++requestId
      const bounds = map.getBounds()
      const bbox = [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()].join(',')
      setForecastMapStatus('Loading national forecast points…')
      try {
        const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
        const url = apiBase + '/api/forecast/grid?bbox=' + encodeURIComponent(bbox) + '&horizon=' + forecastMapHorizon + '&limit=5000'
        const response = await fetch(url)
        if (!response.ok) throw new Error(response.status === 404 ? 'No forecast cells in this view or horizon.' : 'Forecast grid API returned ' + response.status)
        const payload = await response.json()
        if (!active || currentRequest !== requestId) return
        source()?.setData(payload)
        setForecastMapStatus((payload.feature_count || 0) + ' forecast points · ' + forecastMapHorizon + '. Research preview.')
      } catch (error) { if (active && currentRequest === requestId) clear(error instanceof Error ? error.message : 'Unable to load forecast grid.') }
    }
    map.on('moveend', loadForecast)
    if (map.isStyleLoaded()) loadForecast(); else map.once('load', loadForecast)
    return () => { active = false; map.off('moveend', loadForecast); map.off('load', loadForecast) }
  }, [started, tab, forecastMapEnabled, forecastMapHorizon, forecastReadiness])
  React.useEffect(() => {
    const map = mapRef.current
    if (!map || !provinceBoundaries) return
    const update = () => { const source = map.getSource('province-boundaries') as maplibregl.GeoJSONSource | undefined; if (source) source.setData(provinceBoundaries as unknown as Parameters<maplibregl.GeoJSONSource['setData']>[0]) }
    if (map.isStyleLoaded()) update(); else map.once('load', update)
  }, [provinceBoundaries, tab])
    React.useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getLayer('province-boundary-fill')) return
    const update = () => {
      if (!map.getLayer('province-boundary-fill')) return
      map.setPaintProperty('province-boundary-fill', 'fill-opacity', ['case', ['==', ['coalesce', ['get', 'shapeName'], ['get', 'shapeName_1'], ['get', 'name']], selectedProvince], 0.28, 0.035])
      map.setPaintProperty('province-boundary-fill', 'fill-color', ['case', ['==', ['get', 'shapeName'], selectedProvince], '#d58a4c', '#779b82'])
      map.setPaintProperty('province-boundary-lines', 'line-width', ['case', ['==', ['get', 'shapeName'], selectedProvince], 2.2, 0.8])
    }
    if (map.isStyleLoaded()) update(); else map.once('load', update)
  }, [selectedProvince, tab])

  React.useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const update = () => {
      const source = map.getSource('temporary-hotspots') as maplibregl.GeoJSONSource | undefined
      if (source) source.setData({
        type: 'FeatureCollection',
        features: temporaryHotspots.map(point => ({
          type: 'Feature' as const,
          geometry: { type: 'Point' as const, coordinates: [point.longitude, point.latitude] as [number, number] },
          properties: { id: point.id, note: point.note, temporary: true }
        }))
      })
    }
    if (map.isStyleLoaded()) update(); else map.once('load', update)
  }, [temporaryHotspots, tab])
  const addTemporaryHotspot = () => {
    const latitude = Number(manualLatitude), longitude = Number(manualLongitude)
    if (!manualLatitude.trim() || !manualLongitude.trim() || !Number.isFinite(latitude) || !Number.isFinite(longitude) || latitude < -11 || latitude > 6 || longitude < 94 || longitude > 142) {
      setManualPointError('Masukkan koordinat valid di wilayah cakupan Indonesia: latitude -11 hingga 6, longitude 94 hingga 142.')
      return
    }
    const optionalNumber = (value: string) => value.trim() === '' ? null : Number(value)
    const numericFields = [['FRP', manualFrp, 0, 100000], ['Brightness temperature', manualBrightness, 150, 500], ['Suhu udara', manualAirTemperature, -10, 60], ['Kelembapan', manualHumidity, 0, 100], ['Kecepatan angin', manualWindSpeed, 0, 100], ['Arah angin', manualWindDirection, 0, 360], ['Curah hujan', manualRainfall, 0, 2000]] as const
    const invalid = numericFields.find(field => field[1].trim() !== '' && (!Number.isFinite(Number(field[1])) || Number(field[1]) < field[2] || Number(field[1]) > field[3]))
    if (invalid) { setManualPointError(invalid[0] + ' harus berada dalam rentang ' + invalid[2] + '–' + invalid[3] + '.'); return }
    const point = { id: 'manual-' + Date.now() + '-' + temporaryHotspots.length, latitude, longitude, note: manualNote.trim(), recordedAt: manualRecordedAt, source: manualSource, confidence: manualConfidence, frp: optionalNumber(manualFrp), brightness: optionalNumber(manualBrightness), airTemperature: optionalNumber(manualAirTemperature), humidity: optionalNumber(manualHumidity), windSpeed: optionalNumber(manualWindSpeed), windDirection: optionalNumber(manualWindDirection), rainfall24h: optionalNumber(manualRainfall), landCover: manualLandCover, status: manualStatus }
    setTemporaryHotspots(current => [...current, point])
    setManualPointError('')
    setManualLatitude(''); setManualLongitude(''); setManualNote(''); setManualRecordedAt('')
    setManualFrp(''); setManualBrightness(''); setManualAirTemperature(''); setManualHumidity(''); setManualWindSpeed(''); setManualWindDirection(''); setManualRainfall('')
    mapRef.current?.flyTo({ center: [longitude, latitude], zoom: 6, duration: 650 })
  }
  React.useEffect(() => {
    const map = mapRef.current
    if (!map || !firmsData) return
    const update = () => {
      const source = map.getSource('firms-detections') as maplibregl.GeoJSONSource | undefined
      if (source) source.setData({ type: 'FeatureCollection', features: visibleFirmsFeatures } as unknown as Parameters<maplibregl.GeoJSONSource['setData']>[0])
    }
    if (map.isStyleLoaded()) update(); else map.once('load', update)
  }, [firmsData, visibleFirmsFeatures, tab])
  if (!started) return <Landing onStart={() => setStarted(true)} />
  return <div className="app-shell"><aside className={menu ? 'sidebar open' : 'sidebar'}><a className="brand" href="#home" onClick={() => setTab('Forest Fire Map')}><span className="brand-mark">K</span><span>karhutla<span className="brand-light">guard</span><small>FOREST INTELLIGENCE</small></span></a><div className="side-label">WORKSPACE</div><nav>{nav.map(item => <button key={item.name} className={tab === item.name ? 'nav-item active' : 'nav-item'} onClick={() => { setTab(item.name); setMenu(false) }}><span className="nav-icon">{item.icon}</span>{item.name}{item.name === 'Forecasting' && <span className="pending-dot"/>}</button>)}</nav><div className="side-bottom"><div className="status-line"><span className="green-dot"/> DEMO ENVIRONMENT</div><div className="side-note">A research prototype for a safer tomorrow.</div><div className="profile"><div className="avatar">KG</div><div><b>Demo workspace</b><small>Local preview</small></div><span className="more">···</span></div></div></aside><main className="main"><header className="topbar"><button className="hamburger" onClick={() => setMenu(!menu)}>☰</button><div className="breadcrumb">Workspace <span>/</span> <b>{tab}</b></div><div className="top-right"><span className="live-label"><i/> DEMO MODE</span><div className="user-badge">KG</div></div></header><div className="content"><div className="demo-banner"><span className="demo-icon">✳</span><div><b>{tab === 'Forecast Insights' ? 'Acquired FIRMS sample' : 'Research preview environment'}</b><span>{tab === 'Forecast Insights' ? 'Descriptive satellite-detection sample only; incomplete coverage and no forecast output.' : 'Acquired satellite detections and research-preview forecasts. No live monitoring or operational forecasts.'}</span></div><span className="banner-tag">NOT OPERATIONAL</span></div>
{tab === 'Forest Fire Map' && <><div className="page-heading"><div><div className="eyebrow">MONITORING OVERVIEW <span>•</span> 22 DEC 2026</div><h1>Forest Fire Map</h1><p>Explore the landscape with transparent, responsibly labeled demo data.</p></div><span className="synthetic-tag">DEMO FIXTURE</span></div><div className="map-filter-row"><label htmlFor="firms-start">From</label><input id="firms-start" type="date" min="2026-12-19" max="2026-12-23" value={firmsStartDate} onChange={event => setFirmsStartDate(event.target.value)}/><label htmlFor="firms-end">To</label><input id="firms-end" type="date" min="2026-12-19" max="2026-12-23" value={firmsEndDate} onChange={event => setFirmsEndDate(event.target.value)}/><label htmlFor="firms-sensor">Satellite</label><select id="firms-sensor" value={firmsSatellite} onChange={event => setFirmsSatellite(event.target.value)}><option value="ALL">All sensors</option><option value="NOAA-20">NOAA-20</option><option value="NOAA-21">NOAA-21</option></select><label htmlFor="firms-confidence">Confidence</label><select id="firms-confidence" value={firmsConfidence} onChange={event => setFirmsConfidence(event.target.value)}><option value="ALL">All confidence</option><option value="H">High (H)</option><option value="N">Nominal (N)</option><option value="L">Low (L)</option><option value="UNKNOWN">Unknown</option></select><label htmlFor="firms-min-frp">Min FRP</label><input id="firms-min-frp" className="frp-filter" type="number" min="0" step="0.1" value={firmsMinFrp} onChange={event => setFirmsMinFrp(event.target.value)} title="Minimum fire radiative power in MW"/><button className="text-action" onClick={() => { setFirmsStartDate('2026-12-19'); setFirmsEndDate('2026-12-23'); setFirmsSatellite('ALL'); setFirmsConfidence('ALL'); setFirmsMinFrp('0'); mapRef.current?.flyTo({ center: [117, -2], zoom: 3.1 }) }}>Reset filters</button></div><section className="panel manual-hotspot-panel"><div className="panel-head"><div><h2>Tambahkan titik hotspot sementara</h2><p>Masukkan koordinat untuk menampilkan marker demo pribadi pada peta.</p></div><span className="temporary-tag">SESSION ONLY</span></div><div className="manual-hotspot-form manual-hotspot-form-rich">
<div className="manual-form-section"><h3>Lokasi & waktu observasi</h3><div className="manual-form-grid">
<label>Latitude<input type="number" min="-11" max="6" step="0.0001" placeholder="-0.5071" value={manualLatitude} onChange={event => setManualLatitude(event.target.value)}/></label>
<label>Longitude<input type="number" min="94" max="142" step="0.0001" placeholder="101.4478" value={manualLongitude} onChange={event => setManualLongitude(event.target.value)}/></label>
<label>Waktu observasi<input type="datetime-local" value={manualRecordedAt} onChange={event => setManualRecordedAt(event.target.value)}/></label>
<label>Sumber laporan<select value={manualSource} onChange={event => setManualSource(event.target.value)}><option value="field_observation">Observasi lapangan</option><option value="community_report">Laporan masyarakat</option><option value="drone_observation">Observasi drone</option><option value="other">Lainnya</option></select></label>
</div></div>
<div className="manual-form-section"><h3>Karakteristik hotspot</h3><div className="manual-form-grid">
<label>Tingkat keyakinan<select value={manualConfidence} onChange={event => setManualConfidence(event.target.value)}><option value="high">Tinggi</option><option value="medium">Sedang</option><option value="low">Rendah</option><option value="unknown">Belum diketahui</option></select></label>
<label>Status verifikasi<select value={manualStatus} onChange={event => setManualStatus(event.target.value)}><option value="unverified">Belum diverifikasi</option><option value="pending">Menunggu pemeriksaan</option><option value="field_checked">Sudah diperiksa lapangan</option><option value="false_alarm">Indikasi tidak valid</option></select></label>
<label>FRP (MW)<input type="number" min="0" max="100000" step="0.1" placeholder="Opsional" value={manualFrp} onChange={event => setManualFrp(event.target.value)}/></label>
<label>Brightness temperature (K)<input type="number" min="150" max="500" step="0.1" placeholder="Opsional" value={manualBrightness} onChange={event => setManualBrightness(event.target.value)}/></label>
<label>Tutupan lahan<select value={manualLandCover} onChange={event => setManualLandCover(event.target.value)}><option value="unknown">Belum diketahui</option><option value="forest">Hutan</option><option value="peatland">Gambut</option><option value="plantation">Perkebunan</option><option value="agriculture">Pertanian</option><option value="grassland">Semak / padang rumput</option><option value="settlement">Permukiman</option><option value="other">Lainnya</option></select></label>
<label>Catatan observasi<input type="text" maxLength={160} placeholder="Contoh: asap terlihat dari akses jalan..." value={manualNote} onChange={event => setManualNote(event.target.value)}/></label>
</div></div>
<div className="manual-form-section"><h3>Kondisi lingkungan (opsional)</h3><div className="manual-form-grid">
<label>Suhu udara (°C)<input type="number" min="-10" max="60" step="0.1" value={manualAirTemperature} onChange={event => setManualAirTemperature(event.target.value)} placeholder="°C"/></label>
<label>Kelembapan relatif (%)<input type="number" min="0" max="100" step="1" value={manualHumidity} onChange={event => setManualHumidity(event.target.value)} placeholder="0–100"/></label>
<label>Kecepatan angin (m/s)<input type="number" min="0" max="100" step="0.1" value={manualWindSpeed} onChange={event => setManualWindSpeed(event.target.value)} placeholder="m/s"/></label>
<label>Arah angin (°)<input type="number" min="0" max="360" step="1" value={manualWindDirection} onChange={event => setManualWindDirection(event.target.value)} placeholder="0–360°"/></label>
<label>Curah hujan 24 jam (mm)<input type="number" min="0" max="2000" step="0.1" value={manualRainfall} onChange={event => setManualRainfall(event.target.value)} placeholder="mm"/></label>
</div></div>
<button type="button" className="forecast-run-button" onClick={addTemporaryHotspot}>Simpan titik ke sesi demo</button></div>{manualPointError && <p className="catalog-error">{manualPointError}</p>}<div className="manual-hotspot-meta"><span>● {temporaryHotspots.length} laporan sementara</span><span>Hanya tersimpan di sesi browser</span><button type="button" className="text-action" disabled={!temporaryHotspots.length} onClick={() => setTemporaryHotspots([])}>Hapus semua</button></div>{temporaryHotspots.length > 0 && <div className="manual-hotspot-list">{temporaryHotspots.map(point => <div key={point.id}><span><b>{point.note || 'User hotspot'} · {point.status.replaceAll('_',' ')}</b><small>{point.latitude.toFixed(4)}, {point.longitude.toFixed(4)} · {point.recordedAt || 'Waktu tidak diisi'} · {point.source.replaceAll('_',' ')}</small><small>{point.frp == null ? 'FRP —' : 'FRP ' + point.frp + ' MW'} · {point.confidence} confidence · {point.landCover}</small></span><button type="button" className="text-action" onClick={() => setTemporaryHotspots(current => current.filter(item => item.id !== point.id))}>Hapus</button></div>)}</div>}<small className="catalog-footnote">Semua atribut adalah input manual pengguna, bukan pembacaan sensor otomatis. Status verifikasi merupakan label laporan, bukan validasi independen. Marker ungu tidak masuk ke FIRMS, tidak dikirim ke backend, dan tidak mengubah model CRC Sparse. Seluruh laporan hilang saat halaman dimuat ulang atau ditutup.</small></section><section className="map-layout"><div className="panel map-panel"><div className="panel-head"><div><h2>Indonesia overview</h2><p>Acquired FIRMS VIIRS thermal-anomaly detections</p></div><div className="map-legend"><i className="firms-legend"/> FIRMS detection <i className="forecast-legend"/> Forecast preview</div></div><div className="map-canvas"><div ref={mapNode} className="maplibre-mount"/></div><div className="map-foot"><span><i className="firms-legend"/> {visibleFirmsFeatures.length.toLocaleString()} / {firmsData?.feature_count ?? '—'} FIRMS detections {firmsLoading ? '· updating' : ''}</span><span><i className="spatial-grid-legend"/> {spatialGridCount.toLocaleString()} grid cells</span></div><div className="spatial-grid-status">{spatialGridStatus}</div>{selectedSpatialCell && <div className="spatial-cell-detail"><div><b>{selectedSpatialCell.grid_id}</b><small>Selected 5 km target-grid cell</small></div><div><span>Cell area</span><strong>{selectedSpatialCell.cell_area_km2.toFixed(2)} km²</strong></div><div><span>Land fraction</span><strong>{(selectedSpatialCell.land_fraction * 100).toFixed(1)}%</strong></div><div><span>Centroid</span><strong>{selectedSpatialCell.centroid_lat.toFixed(4)}, {selectedSpatialCell.centroid_lon.toFixed(4)}</strong></div><label className="spatial-cell-date-control">Daily record date<input type="date" min={spatialReadiness?.date_range?.[0] || undefined} max={spatialReadiness?.date_range?.[1] || undefined} value={spatialCellDate} onChange={event => setSpatialCellDate(event.target.value)} disabled={!spatialReadiness?.date_range} /></label><button type="button" className="text-action" onClick={() => setSelectedSpatialCell(null)}>Clear selection</button></div>}{spatialCellLoading && <div className="spatial-cell-data-status">Loading daily FIRMS and ERA5-Land attributes…</div>}{spatialCellError && <div className="spatial-cell-data-status spatial-cell-data-error">{spatialCellError}</div>}{selectedSpatialPanel && <div className="spatial-cell-panel"><div className="spatial-cell-panel-head"><b>Daily dataset values</b><span>{selectedSpatialPanel.date} · UTC</span></div><div className="spatial-cell-values"><div><span>VIIRS hotspot detections</span><strong>{selectedSpatialPanel.record.firms_covered === true ? String(selectedSpatialPanel.record.firms_hotspot_count ?? 0) : 'Not covered'}</strong><small>Thermal anomalies, not confirmed fires</small></div>{Object.entries(selectedSpatialPanel.record).filter(([key]) => !['grid_id','date','firms_hotspot_count','firms_covered'].includes(key)).map(([key,value]) => <div key={key}><span>{key.replaceAll('_',' ')}</span><strong>{typeof value === 'number' ? value.toFixed(3) : value == null ? 'No data' : String(value)}</strong></div>)}</div><div className="spatial-cell-source-notes">{Object.values(selectedSpatialPanel.source_notes).map(note => <p key={note}>{note}</p>)}</div></div>}</div><aside className="panel summary-panel"><div className="panel-head"><div><h2>Snapshot</h2><p>Fixture summary</p></div><span className="spark">✳</span></div><div className="metric"><span>FIRMS DETECTIONS</span><strong>{firmsData?.feature_count.toLocaleString() ?? '—'}</strong><small>Acquired sample · not confirmed fires</small></div><div className="sensor-summary"><div><i className="sensor-20-legend"/> NOAA-20 <b>{firmsData?.sensors['NOAA-20']?.toLocaleString() ?? '—'}</b></div><div><i className="sensor-21-legend"/> NOAA-21 <b>{firmsData?.sensors['NOAA-21']?.toLocaleString() ?? '—'}</b></div></div><div className="metric"><span>ACQUISITION WINDOW</span><strong className="date-value">19–23 Dec 2026</strong><small>Stored sample; not live</small></div>{selectedHotspot && <div className="hotspot-detail"><div className="hotspot-detail-head"><b>Selected detection</b><div><button className="text-action" onClick={() => mapRef.current?.flyTo({ center: selectedHotspot.geometry.coordinates, zoom: 6, duration: 650 })}>Focus map</button><button className="text-action" onClick={() => setSelectedHotspot(null)}>Clear</button></div></div><span className="hotspot-sensor">{selectedHotspot.properties.satellite}</span><strong>{selectedHotspot.properties.acq_date} · {selectedHotspot.properties.acq_time.padStart(4, '0')} UTC</strong><dl><div><dt>Coordinates</dt><dd>{selectedHotspot.geometry.coordinates[1].toFixed(4)}, {selectedHotspot.geometry.coordinates[0].toFixed(4)}</dd></div><div><dt>Confidence</dt><dd>{selectedHotspot.properties.confidence || 'Not supplied'}</dd></div><div><dt>Fire radiative power</dt><dd>{selectedHotspot.properties.frp == null ? 'Not supplied' : `${selectedHotspot.properties.frp} MW`}</dd></div><div><dt>Day / night</dt><dd>{selectedHotspot.properties.daynight || 'Not supplied'}</dd></div></dl><small>Satellite hotspot detection only; not a confirmed fire.</small></div>}<div className="mini-warning">ⓘ &nbsp; FIRMS hotspots are satellite detections, not confirmed fires. Missing dates are not zero activity.</div></aside></section><section className="panel spatial-readiness-panel"><div className="panel-head"><div><h2>5 km spatial dataset</h2><p>Preprocessing artifact readiness · backend-reported status</p></div><span className={spatialReadiness?.available ? "source-status" : "synthetic-tag"}>{spatialLoading ? "CHECKING" : spatialReadiness?.status?.replaceAll("_", " ").toUpperCase() || "NOT CHECKED"}</span></div>{spatialError && <div className="catalog-message catalog-error">Spatial readiness unavailable: {spatialError} <button className="text-action" onClick={() => setSpatialRetry(value => value + 1)}>Retry</button></div>}{spatialLoading && !spatialReadiness && <div className="catalog-message">Checking whether the spatial artifact is installed in this API runtime…</div>}{spatialReadiness && <><p className="spatial-readiness-message">{spatialReadiness.message}</p><div className="spatial-readiness-metrics"><div><span>GRID CELLS</span><strong>{spatialReadiness.grid_cells?.toLocaleString() ?? "—"}</strong></div><div><span>MONTHS AVAILABLE</span><strong>{spatialReadiness.months_available.length} / {spatialReadiness.expected_months}</strong></div><div><span>GRID FILE</span><strong>{spatialReadiness.grid_available ? "Available" : "Missing"}</strong></div><div><span>DAILY PANEL</span><strong>{spatialReadiness.panel_available ? "Available" : "Not installed"}</strong></div><div><span>PEATLAND</span><strong>{spatialReadiness.static_features.peatland == null ? "Not in 2026 bundle" : spatialReadiness.static_features.peatland ? "Included" : "Not included"}</strong></div><div><span>WORLDCOVER</span><strong>{spatialReadiness.static_features.worldcover == null ? "Not in 2026 bundle" : spatialReadiness.static_features.worldcover ? "Included" : "Not included"}</strong></div></div><div className="spatial-readiness-note"><b>Map layer:</b> {spatialReadiness.map_layer_available ? "Available" : "Not connected to the map yet."} {spatialReadiness.limitations.map(item => <span key={item}>{item}</span>)}</div></>}</section><section className="panel province-summary"><div className="panel-head"><div><h2>Hotspot detections by province</h2><p>Point-in-polygon assignment using geoBoundaries ADM1 (2017 reference boundaries); current map filters apply.</p></div><span className="source-status">SPATIAL SUMMARY</span></div>{provinceBoundaryError && <div className="catalog-message catalog-error">Province boundaries unavailable: {provinceBoundaryError}</div>}{!provinceBoundaries && !provinceBoundaryError && <div className="catalog-message">Loading province boundaries…</div>}{provinceBoundaries && <><div className="province-summary-meta">{provinceCounts.filter(item => item.count > 0).length} provinces with detections · {provinceCounts.reduce((sum, item) => sum + item.count, 0)} assigned detections</div><div className="province-bars">{provinceCounts.filter(item => item.count > 0).map(item => <button type="button" className={selectedProvince === item.name ? 'province-bar-row selected' : 'province-bar-row'} key={item.name} onClick={() => setSelectedProvince(item.name)} aria-pressed={selectedProvince === item.name}><span>{item.name}</span><div><i style={{ width: `${Math.max(2, item.count / Math.max(1, provinceCounts[0]?.count || 1) * 100)}%` }}/></div><b>{item.count}</b></button>)}</div>{selectedProvince && <div className="province-detail"><div className="province-detail-head"><b>{selectedProvince}</b><div><button className="text-action" onClick={() => { const boundary = provinceBoundaries?.features.find(feature => String(feature.properties.shapeName || feature.properties.shapeName_1 || feature.properties.name || 'Unknown province') === selectedProvince); if (boundary) mapRef.current?.fitBounds(provinceBounds(boundary), { padding: 55, maxZoom: 7, duration: 700 }) }}>Focus map</button><button className="text-action" onClick={() => setSelectedProvince('')}>Clear selection</button></div></div><div className="province-detail-metrics"><div><span>FILTERED DETECTIONS</span><strong>{selectedProvinceDetections.length}</strong></div><div><span>NOAA-20</span><strong>{selectedProvinceSensors.noaa20}</strong></div><div><span>NOAA-21</span><strong>{selectedProvinceSensors.noaa21}</strong></div></div><small>Breakdown reflects the active date, satellite, confidence, and minimum-FRP filters.</small><div className="province-detection-list"><div className="province-detection-list-head"><b>Recent detections</b><span>Latest {Math.min(10, selectedProvinceDetections.length)} of {selectedProvinceDetections.length}</span></div>{recentProvinceDetections.length === 0 ? <p className="province-empty">No detections match the current filters in this province.</p> : <div className="table-wrap"><table><thead><tr><th>DATE / UTC</th><th>SATELLITE</th><th>CONF.</th><th>FRP (MW)</th><th>DAY/NIGHT</th><th></th></tr></thead><tbody>{recentProvinceDetections.map((detection, index) => <tr key={`${detection.properties.acq_date}-${detection.properties.acq_time}-${detection.properties.satellite}-${index}`}><td>{detection.properties.acq_date}<small className="province-time">{detection.properties.acq_time.padStart(4, '0')}</small></td><td>{detection.properties.satellite}</td><td>{detection.properties.confidence || '—'}</td><td>{detection.properties.frp ?? '—'}</td><td>{detection.properties.daynight || '—'}</td><td><button type="button" className="province-detection-focus" onClick={() => { setSelectedHotspot(detection); mapRef.current?.flyTo({ center: detection.geometry.coordinates, zoom: Math.max(mapRef.current?.getZoom() || 0, 5.5), duration: 650 }) }}>Locate</button></td></tr>)}</tbody></table></div>}</div></div>}<small className="catalog-footnote">Detections outside province polygons may remain unassigned. Counts are satellite detections, not confirmed fires. Boundary source: geoBoundaries, OpenStreetMap/Wambacher, ODbL 1.0; 2017 boundary reference.</small></>}</section><section className="panel unavailable-layers"><div><b>Layer status</b><span>Tab peta aktif untuk FIRMS dan forecast preview. Layer tambahan hanya ditampilkan jika sumber datanya tersedia.</span></div><span className="layer-ready">FIRMS VIIRS · acquired sample</span><span className="layer-pending">Batas administrasi · belum diaktifkan</span><span className="layer-pending">Land cover / peatland · tidak ada di bundle 2026</span><button type="button" className={forecastMapEnabled ? "forecast-layer-toggle active" : "forecast-layer-toggle"} disabled={!forecastReadiness?.forecast_available} onClick={() => setForecastMapEnabled(value => !value)}>{forecastMapEnabled ? "Hide forecast" : "Forecast overlay"}</button><select aria-label="Forecast horizon" value={forecastMapHorizon} onChange={event => setForecastMapHorizon(event.target.value as "T+1" | "T+3" | "T+7")} disabled={!forecastReadiness?.forecast_available}><option value="T+1">T+1</option><option value="T+3">T+3</option><option value="T+7">T+7</option></select></section><div className="forecast-map-status">{forecastMapStatus}</div>
<section className="panel firms-records"><div className="panel-head"><div><h2>FIRMS satellite detections</h2><p>{selectedProvince ? `Province scope: ${selectedProvince}. ` : ''}{firmsData?.coverage_note || 'Acquired five-day sample only.'}</p></div><div className="firms-table-actions">{selectedProvince && <button type="button" className="text-action" onClick={() => setSelectedProvince('')}>Clear province scope</button>}<span className="source-status">NOT CONFIRMED FIRES</span></div></div>
{firmsLoading && <div className="catalog-message">Loading FIRMS detections…</div>}
{firmsError && <div className="catalog-message catalog-error"><span>{firmsError}</span><button onClick={() => setFirmsRetry(value => value + 1)}>Retry</button></div>}
{!firmsLoading && !firmsError && firmsData && <><div className="firms-counts"><span>NOAA-20 <b>{selectedProvince ? selectedProvinceSensors.noaa20 : firmsData.sensors['NOAA-20'] ?? 0}</b></span><span>NOAA-21 <b>{selectedProvince ? selectedProvinceSensors.noaa21 : firmsData.sensors['NOAA-21'] ?? 0}</b></span><span>{selectedProvince ? 'PROVINCE' : 'VISIBLE'} <b>{firmsTableFeatures.length}</b></span><span>TOTAL SAMPLE <b>{firmsData.feature_count}</b></span></div><div className="table-wrap"><table><thead><tr><th>ACQUISITION DATE</th><th>TIME (UTC)</th><th>SATELLITE</th><th>CONFIDENCE</th><th>FRP (MW)</th><th>DAY/NIGHT</th><th></th></tr></thead><tbody>{firmsTablePageItems.map((feature, index) => <tr key={`${feature.properties.acq_date}-${feature.properties.acq_time}-${feature.properties.satellite}-${safeFirmsTablePage}-${index}`} className={isSameFirm(selectedHotspot, feature) ? 'firms-row-selected' : ''} tabIndex={0} aria-label={`Locate detection ${feature.properties.acq_date} ${feature.properties.acq_time} UTC, ${feature.properties.satellite}`} onClick={() => locateFirm(feature)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); locateFirm(feature) } }}><td>{feature.properties.acq_date}</td><td>{feature.properties.acq_time.padStart(4, '0')}</td><td>{feature.properties.satellite}</td><td>{feature.properties.confidence || '—'}</td><td>{feature.properties.frp ?? '—'}</td><td>{feature.properties.daynight || '—'}</td><td><button type="button" className="province-detection-focus" onClick={event => { event.stopPropagation(); locateFirm(feature) }}>Locate</button></td></tr>)}</tbody></table></div><div className="firms-pagination"><span>Showing {firmsTableFeatures.length ? safeFirmsTablePage * firmsTablePageSize + 1 : 0}–{Math.min((safeFirmsTablePage + 1) * firmsTablePageSize, firmsTableFeatures.length)} of {firmsTableFeatures.length}</span><div><button type="button" disabled={safeFirmsTablePage === 0} onClick={() => setFirmsTablePage(page => Math.max(0, page - 1))}>Previous</button><span>Page {safeFirmsTablePage + 1} / {firmsTablePageCount}</span><button type="button" disabled={safeFirmsTablePage >= firmsTablePageCount - 1} onClick={() => setFirmsTablePage(page => Math.min(firmsTablePageCount - 1, page + 1))}>Next</button></div></div><div className="catalog-footnote">Sorted newest first. {selectedProvince ? 'Province-scoped' : 'Filtered'} detections from {firmsData.feature_count} acquired records. Raw source samples remain separate by satellite; no cross-sensor deduplication was applied.</div></>}
</section></>}
{tab === 'Forecasting' && <ForecastingWorkspace temporaryHotspots={temporaryHotspots} readiness={forecastReadiness} loading={forecastLoading} error={forecastError} onRetry={() => setForecastRetry(value => value + 1)} />}
{tab === 'Forecast Insights' && <><div className="page-heading"><div><div className="eyebrow">OBSERVATION EXPLORATION <span>•</span> ACQUIRED FIRMS SAMPLE</div><h1>Forecast Insights</h1><p>Descriptive analysis of acquired satellite hotspot detections. This is not a forecast or fire-risk estimate.</p></div><span className="source-status">SAMPLE ONLY</span></div>
{insightsLoading && <section className="panel catalog-message">Loading descriptive FIRMS insights…</section>}
{insightsError && <section className="panel catalog-error"><span>{insightsError}</span><button onClick={() => setInsightsRetry(value => value + 1)}>Retry</button></section>}
{firmsInsights && !insightsLoading && <><div className="horizon-grid insights-metrics"><div className="panel horizon"><span className="horizon-label">ACQUIRED DETECTIONS</span><b>{firmsInsights.total_detections.toLocaleString()}</b><small>NOAA-20 + NOAA-21 sample rows</small></div><div className="panel horizon"><span className="horizon-label">DATES WITH RECORDS</span><b>{firmsInsights.dates_with_records.length}</b><small>Only dates represented in CSV files</small></div><div className="panel horizon"><span className="horizon-label">MEAN FRP</span><b>{firmsInsights.mean_frp_mw == null ? '—' : firmsInsights.mean_frp_mw.toFixed(2)}</b><small>MW · records with valid FRP</small></div></div>
<section className="panel chart-panel"><div className="panel-head"><div><h2>Detections by acquisition date</h2><p>Counts of records in the acquired sample, split by satellite</p></div><span className="source-status">OBSERVED SAMPLE</span></div><div className="insights-daily">{firmsInsights.daily.map(day => <div className="insight-day" key={day.date}><span>{day.date.slice(5)}</span><div className="insight-bars"><i title={`NOAA-20: ${day.noaa20}`} style={{height: `${Math.max(3, day.noaa20 / Math.max(...firmsInsights.daily.map(d => d.detections), 1) * 100)}%`}}/><i title={`NOAA-21: ${day.noaa21}`} style={{height: `${Math.max(3, day.noaa21 / Math.max(...firmsInsights.daily.map(d => d.detections), 1) * 100)}%`}}/></div><b>{day.detections}</b></div>)}</div><div className="map-legend"><i className="firms-legend"/> NOAA-20 <i className="sensor-21-legend"/> NOAA-21</div></section>
<section className="panel chart-panel"><div className="panel-head"><div><h2>Day / night distribution</h2><p>Based on the source daynight field</p></div></div><div className="firms-counts"><span>DAY <b>{firmsInsights.daynight.D}</b></span><span>NIGHT <b>{firmsInsights.daynight.N}</b></span><span>UNKNOWN <b>{firmsInsights.daynight.unknown}</b></span></div><div className="catalog-footnote">{firmsInsights.coverage_note}</div></section>
<section className="panel scenario whatif-panel"><div className="scenario-copy"><span className="scenario-icon">◇</span><div><span className="eyebrow">WHAT-IF EXPLORER · CRC SPARSE</span><h2>Compare baseline and modified scenario</h2><p>Masukkan koordinat lokasi; sistem mencari sel 5 km yang mencakup titik tersebut, lalu melatih dua model CRC Sparse dari daily panel yang sama.</p></div></div><div className="whatif-controls"><div className="scenario-parameter-grid">
<label className="scenario-slider"><span>Latitude · lintang</span><input type="number" step="0.000001" min="-11.5" max="6.5" value={whatIfLatitude} onChange={event => setWhatIfLatitude(event.target.value)} /></label>
<label className="scenario-slider"><span>Longitude · bujur</span><input type="number" step="0.000001" min="94" max="142" value={whatIfLongitude} onChange={event => setWhatIfLongitude(event.target.value)} /></label>
<label className="scenario-slider"><span>Tanggal awal</span><input type="date" value={whatIfStartDate} min="2026-01-01" max="2026-12-17" onChange={event => setWhatIfStartDate(event.target.value)} /></label>
<label className="scenario-slider"><span>Tanggal akhir</span><input type="date" value={whatIfEndDate} min="2026-01-01" max="2026-12-17" onChange={event => setWhatIfEndDate(event.target.value)} /></label>
<label className="scenario-slider"><span>Curah hujan skenario pada hari terakhir <b>{whatIf.rainfall} mm</b></span><input type="range" min="0" max="200" step="1" value={whatIf.rainfall} onChange={event => setWhatIf(current => ({...current,rainfall:Number(event.target.value)}))}/></label>
<label className="scenario-slider"><span>Suhu skenario pada hari terakhir <b>{whatIf.temperature} °C</b></span><input type="range" min="15" max="45" step="0.5" value={whatIf.temperature} onChange={event => setWhatIf(current => ({...current,temperature:Number(event.target.value)}))}/></label>
</div></div><section className="panel whatif-baseline-compare">
<div className="panel-head"><div><h3>Baseline CRC Sparse vs Scenario CRC Sparse</h3><p>Training ulang pada satu grid menggunakan daily panel 2026; skenario mengubah fitur lingkungan pada hari observasi terakhir.</p></div><span className="source-status">{whatIfResult ? 'RERUN COMPLETE' : 'READY TO RUN'}</span></div>
<div className="whatif-run-actions"><button type="button" className="forecast-run-button" onClick={runWhatIf} disabled={whatIfBusy || !whatIfLatitude.trim() || !whatIfLongitude.trim()}>{whatIfBusy ? 'Menjalankan dua inferensi CRC Sparse…' : 'Run baseline & scenario CRC'}</button><span className="catalog-footnote">Pilih 30–365 hari berurutan. Seluruh hari harus memiliki FIRMS coverage dan fitur suhu serta hujan ERA5-Land.</span></div>
{whatIfError && <div className="catalog-message catalog-error">{whatIfError}</div>}
{whatIfResult && <>
<div className="whatif-compare-columns"><div><b>Baseline · input aktual</b><strong>{whatIfResult.actual_final_day_inputs.temperature_c.toFixed(2)} °C</strong><small>Hujan {whatIfResult.actual_final_day_inputs.rainfall_mm.toFixed(2)} mm pada hari terakhir</small></div><div><b>Scenario · input diubah</b><strong>{whatIfResult.scenario_final_day_inputs.temperature_c.toFixed(2)} °C</strong><small>Hujan {whatIfResult.scenario_final_day_inputs.rainfall_mm.toFixed(2)} mm pada hari terakhir</small></div></div>
<div className="catalog-footnote">{whatIfResult.grid_id} · {whatIfResult.date_range[0]} → {whatIfResult.date_range[1]} · {whatIfResult.training_rows} daily rows</div>
<div className="table-wrap"><table><thead><tr><th>HORIZON</th><th>TARGET DATE</th><th>BASELINE CRC</th><th>SCENARIO CRC</th><th>DELTA</th></tr></thead><tbody>{whatIfResult.comparison.map(item => <tr key={item.horizon}><td>{item.horizon}</td><td>{item.target_date}</td><td>{item.baseline_prediction.toFixed(3)}</td><td>{item.scenario_prediction.toFixed(3)}</td><td>{item.absolute_change > 0 ? '+' : ''}{item.absolute_change.toFixed(3)}</td></tr>)}</tbody></table></div>
<ul className="whatif-limitations">{whatIfResult.limitations.map(item => <li key={item}>{item}</li>)}</ul>
</>}
</section><div className="whatif-output-grid"><section className="panel whatif-output-map"><div className="panel-head"><div><h3>Peta titik skenario</h3><p>Marker ungu adalah input manual; marker skenario CRC menandai grid yang dihitung ulang.</p></div><span className="source-status">INPUT MANUAL</span></div><WhatIfMap points={temporaryHotspots} scenarioGrid={whatIfResult ? { grid_id: whatIfResult.grid_id, latitude: whatIfResult.centroid_lat, longitude: whatIfResult.centroid_lon, comparison: whatIfResult.comparison } : null}/></section><section className="panel whatif-output-data"><div className="panel-head"><div><h3>Data observasi skenario</h3><p>Atribut dari input manual pada sesi ini.</p></div><span className="source-status">{temporaryHotspots.length} RECORDS</span></div>{temporaryHotspots.length ? <div className="table-wrap"><table><thead><tr><th>LOKASI</th><th>WAKTU</th><th>STATUS</th><th>FRP</th><th>LINGKUNGAN</th></tr></thead><tbody>{temporaryHotspots.map(point => <tr key={point.id}><td><b>{point.note || 'Manual hotspot'}</b><small>{point.latitude.toFixed(4)}, {point.longitude.toFixed(4)}</small></td><td>{point.recordedAt || '—'}</td><td>{point.status.replaceAll('_', ' ')}</td><td>{point.frp == null ? '—' : point.frp + ' MW'}</td><td>{[point.airTemperature == null ? null : point.airTemperature + ' °C', point.humidity == null ? null : 'RH ' + point.humidity + '%', point.windSpeed == null ? null : point.windSpeed + ' m/s', point.rainfall24h == null ? null : point.rainfall24h + ' mm rain'].filter(Boolean).join(' · ') || 'Not supplied'}</td></tr>)}</tbody></table></div> : <div className="catalog-message">Belum ada titik manual. Tambahkan observasi pada tab Forest Fire Map; peta dan tabel akan terisi otomatis.</div>}</section></div><button type="button" className="text-action" onClick={() => { setWhatIf(current => ({...current,rainfall:20,temperature:32})); setWhatIfResult(null); setWhatIfError('') }}>Reset parameter CRC</button></section></>}</>}{tab === 'About' && <><div className="page-heading"><div><div className="eyebrow">PROJECT NOTES <span>•</span> TRANSPARENCY FIRST</div><h1>About KarhutlaGuard</h1><p>An early interface concept for exploring forest fire monitoring workflows.</p></div></div><section className="about-grid"><article className="panel about-card"><span className="about-icon">✳</span><h2>Purpose</h2><p>KarhutlaGuard is a prototype concept for making forest fire information easier to inspect. This build demonstrates interface structure and data status handling only.</p></article><article className="panel about-card"><span className="about-icon">◉</span><h2>Data provenance</h2><p>The map separates a limited acquired FIRMS hotspot-detection sample from independently toggleable synthetic demo markers. The project also maintains a provenance catalog for reference datasets, with coverage gaps and limitations shown explicitly.</p></article><article className="panel about-card"><span className="about-icon">⌁</span><h2>Forecast status</h2><p>A national forecast preview is displayed only for 5 km cells with sufficient source data. It is not operational, independently approved, or a confirmed-fire forecast.</p></article></section><section className="panel source-catalog"><div className="panel-head"><div><h2>Dataset source catalog</h2><p>Loaded from the backend provenance manifest · not a claim of model-ready coverage</p></div><span className="catalog-source">data/manifest.json</span></div>
{sourcesLoading && <div className="catalog-message">Loading dataset provenance…</div>}
{sourcesError && <div className="catalog-message catalog-error"><span>Could not load the source catalog: {sourcesError}</span><button onClick={() => { setSourcesLoaded(false); setSourcesError(''); setSourcesRetry(value => value + 1) }}>Retry</button></div>}
{!sourcesLoading && !sourcesError && sourcesLoaded && dataSources.length === 0 && <div className="catalog-message">The manifest contains no dataset records.</div>}
{!sourcesLoading && !sourcesError && dataSources.length > 0 && <div className="table-wrap"><table className="source-table"><thead><tr><th>DATASET</th><th>ACQUISITION STATUS</th><th>TEMPORAL COVERAGE</th><th>RESOLUTION</th><th>RECORDS</th></tr></thead><tbody>{dataSources.map(source => <tr key={source.name}><td><b>{source.name}</b><small>{source.source || source.product_version || source.path || 'Source details not listed'}</small>{source.caveats && <details><summary>Limitations</summary><p>{source.caveats}</p></details>}</td><td><span className="source-status">{sourceStatusLabel(source.status)}</span></td><td>{source.temporal_coverage || 'Not specified'}</td><td>{source.spatial_resolution || 'Not specified'}</td><td>{source.record_count == null ? '—' : source.record_count.toLocaleString()}</td></tr>)}</tbody></table></div>}
<div className="catalog-footnote">Acquired samples may be partial. Missing coverage is not zero activity; FIRMS thermal anomalies are not confirmed fires.</div></section><section className="panel limitations"><div><span className="eyebrow">CURRENT LIMITATIONS</span><h2>Demo only. No operational claims.</h2><p>Do not use this interface or its fixture values for emergency response, policy, investment, or land management decisions.</p></div><div className="limit-tags"><span>NO LIVE OBSERVATIONS</span><span>NO MODEL METRICS</span><span>NO VALIDATED PREDICTIONS</span><span>NO CAUSAL CLAIMS</span></div></section><div className="about-foot">Built for transparent prototyping <span>·</span> KarhutlaGuard MVP</div></>}
<footer>KarhutlaGuard <span>·</span> Research prototype <span className="footer-right">Transparency before prediction</span></footer></div></main></div>
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
