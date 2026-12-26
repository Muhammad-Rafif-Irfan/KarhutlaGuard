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

  const [advancedScenario, setAdvancedScenario] = React.useState({ rainfall: 20, temperature: 32, soilMoisture: 0.25 })
  const [advancedBusy, setAdvancedBusy] = React.useState(false)
  const [advancedError, setAdvancedError] = React.useState('')
  const [advancedResult, setAdvancedResult] = React.useState<any>(null)
  const runAdvancedScenario = async () => {
    setAdvancedBusy(true); setAdvancedError(''); setAdvancedResult(null)
    try {
      const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\\/$/, '')
      const response = await fetch(apiBase + '/api/forecast/what-if-advanced', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ latitude: Number(whatIfLatitude), longitude: Number(whatIfLongitude), start_date: whatIfStartDate, end_date: whatIfEndDate, temperature_c: advancedScenario.temperature, rainfall_mm: advancedScenario.rainfall, soil_moisture: advancedScenario.soilMoisture }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Advanced scenario failed: HTTP ' + response.status)
      setAdvancedResult(payload)
    } catch (cause) {
      setAdvancedError(cause instanceof Error ? cause.message : 'Unable to compare advanced environmental conditions.')
    } finally { setAdvancedBusy(false) }
  }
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
      if (!response.ok) throw new Error(payload.detail || 'Scenario request failed: HTTP ' + response.status)
      setWhatIfResult(payload)
    } catch (cause) {
      setWhatIfError(cause instanceof Error ? cause.message : 'Unable to compare the selected conditions.')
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
  const [forecastReadiness, setForecastReadiness] = React.useState<ForecastReadiness | null>(null)
  const [forecastLoading, setForecastLoading] = React.useState(false)
  const [forecastError, setForecastError] = React.useState('')
  const [forecastRetry, setForecastRetry] = React.useState(0)
  const [forecastMapEnabled] = React.useState(false)
  const [forecastMapHorizon] = React.useState<'T+1' | 'T+3' | 'T+7'>('T+1')
  const [, setForecastMapStatus] = React.useState('Forecast overlay is off.')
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
      map.addSource('forecast-grid', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'forecast-grid-circles', type: 'circle', source: 'forecast-grid', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, 3, 5, 5, 8, 7], 'circle-color': ['interpolate', ['linear'], ['coalesce', ['get', 'hotspot_count_prediction'], 0], 0, '#dce8dc', 1, '#e9c46a', 5, '#e58b4a', 20, '#b84432'], 'circle-opacity': 0.88, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1.1 } })
      map.addSource('firms-detections', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addSource('selected-firms-detection', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addSource('province-boundaries', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'province-boundary-fill', type: 'fill', source: 'province-boundaries', paint: { 'fill-color': '#779b82', 'fill-opacity': 0.035 } })
      map.addLayer({ id: 'province-boundary-lines', type: 'line', source: 'province-boundaries', paint: { 'line-color': '#6e8975', 'line-width': 0.8, 'line-opacity': 0.7 } })
      map.addLayer({ id: 'firms-detection-circles', type: 'circle', source: 'firms-detections', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3, 7, 6],
        'circle-color': ['match', ['get', 'satellite'], 'NOAA-20', '#d97745', 'NOAA-21', '#668c5b', '#8b765b'],
        'circle-opacity': 0.82, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 0.7
      } })
      map.addLayer({ id: 'selected-firms-halo', type: 'circle', source: 'selected-firms-detection', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 10, 7, 16], 'circle-color': 'rgba(255,255,255,0)', 'circle-stroke-color': '#173f8a', 'circle-stroke-width': 3.5, 'circle-opacity': 1 } })
      map.addSource('temporary-hotspots', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'temporary-hotspot-circles', type: 'circle', source: 'temporary-hotspots', paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 5, 7, 9], 'circle-color': '#8b5cf6', 'circle-opacity': 0.95, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1.8 } })
      map.on('click', 'temporary-hotspot-circles', event => {
        const feature = event.features?.[0]
        if (!feature?.properties?.id) return
        new maplibregl.Popup({ closeButton: true }).setLngLat(event.lngLat).setText('Added location · ' + String(feature.properties.note || 'User input')).addTo(map)
      })
      map.on('mouseenter', 'temporary-hotspot-circles', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'temporary-hotspot-circles', () => { map.getCanvas().style.cursor = '' })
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
        const p = feature.properties as FirmsFeature['properties']
        const details = `${p.satellite} · ${p.acq_date} ${p.acq_time.padStart(4, '0')} UTC · Confidence ${p.confidence || 'not supplied'} · FRP ${p.frp == null ? 'not supplied' : String(p.frp) + ' MW'} · ${p.daynight === 'D' ? 'Daytime' : p.daynight === 'N' ? 'Nighttime' : 'Day/night not supplied'}`
        new maplibregl.Popup({ closeButton: true, maxWidth: '280px' }).setLngLat(event.lngLat).setText(details).addTo(map)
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
        setForecastMapStatus((payload.feature_count || 0) + ' forecast points · ' + forecastMapHorizon + '')
      } catch (error) { if (active && currentRequest === requestId) clear(error instanceof Error ? error.message : 'Unable to load forecast grid.') }
    }
    map.on('moveend', loadForecast)
    if (map.isStyleLoaded()) loadForecast(); else map.once('load', loadForecast)
    return () => { active = false; map.off('moveend', loadForecast); map.off('load', loadForecast) }
  }, [started, tab, forecastMapEnabled, forecastMapHorizon, forecastReadiness])
  React.useEffect(() => {
    const map = mapRef.current
    if (!map) return
    const update = () => {
      const source = map.getSource('selected-firms-detection') as maplibregl.GeoJSONSource | undefined
      const feature = selectedHotspot ? { type: 'Feature' as const, geometry: selectedHotspot.geometry, properties: selectedHotspot.properties } : null
      source?.setData({ type: 'FeatureCollection', features: feature ? [feature] : [] })
    }
    if (map.isStyleLoaded()) update(); else map.once('load', update)
  }, [selectedHotspot, tab])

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
      setManualPointError('Enter valid coordinates within the Indonesia study area (latitude -11 to 6, longitude 94 to 142).')
      return
    }
    const optionalNumber = (value: string) => value.trim() === '' ? null : Number(value)
    const numericFields = [['FRP', manualFrp, 0, 100000], ['Brightness temperature', manualBrightness, 150, 500], ['Air temperature', manualAirTemperature, -10, 60], ['Humidity', manualHumidity, 0, 100], ['Wind speed', manualWindSpeed, 0, 100], ['Wind direction', manualWindDirection, 0, 360], ['Rainfall', manualRainfall, 0, 2000]] as const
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
  const insightPeakDay = firmsInsights?.daily.reduce((best, day) => day.detections > best.detections ? day : best, firmsInsights.daily[0])
  const insightFirstDay = firmsInsights?.daily[0]
  const insightLastDay = firmsInsights?.daily[firmsInsights.daily.length - 1]
  const insightNoaa20 = firmsInsights?.daily.reduce((sum, day) => sum + day.noaa20, 0) ?? 0
  const insightNoaa21 = firmsInsights?.daily.reduce((sum, day) => sum + day.noaa21, 0) ?? 0
  const insightDayNight = firmsInsights ? (firmsInsights.daynight.D >= firmsInsights.daynight.N ? 'daytime' : 'nighttime') : '—'
  if (!started) return <Landing onStart={() => setStarted(true)} />
  return <div className="app-shell"><aside className={menu ? 'sidebar open' : 'sidebar'}><a className="brand" href="#home" onClick={() => setTab('Forest Fire Map')}><span className="brand-mark" aria-hidden="true"><svg viewBox="0 0 48 48"><path d="M24 5 9 24h9L7 36h13v7h8v-7h13L30 24h9L24 5Z" fill="currentColor"/><path d="M24 13v17" stroke="#dcebd7" strokeWidth="2" strokeLinecap="round"/><circle cx="35" cy="11" r="4" fill="#d58b54" stroke="#f5ead8" strokeWidth="1.5"/></svg></span><span>karhutla<span className="brand-light">guard</span><small>FOREST INTELLIGENCE</small></span></a><div className="side-label">WORKSPACE</div><nav>{nav.map(item => <button key={item.name} className={tab === item.name ? 'nav-item active' : 'nav-item'} onClick={() => { setTab(item.name); setMenu(false) }}><span className="nav-icon">{item.icon}</span>{item.name}{item.name === 'Forecasting' && <span className="pending-dot"/>}</button>)}</nav><div className="side-bottom"><div className="status-line"><span className="green-dot"/> INDONESIA FOREST MONITOR</div><div className="side-note">Forest conditions, hotspot activity and outlook.</div><div className="profile"><div className="avatar">KG</div><div><b>Workspace</b><small>Local preview</small></div><span className="more">···</span></div></div></aside><main className="main"><header className="topbar"><button className="hamburger" onClick={() => setMenu(!menu)}>☰</button><div className="breadcrumb">Workspace <span>/</span> <b>{tab}</b></div><div className="top-right"><span className="live-label"><i/> FOREST MONITOR</span><div className="user-badge">KG</div></div></header><div className="content">
{tab === 'Forest Fire Map' && <><div className="page-heading"><div><div className="eyebrow">HOTSPOT MONITORING</div><h1>Forest Fire Map</h1><p>Explore satellite hotspot detections, acquisition times and areas with the highest activity.</p></div></div><div className="map-filter-row"><label htmlFor="firms-start">From</label><input id="firms-start" type="date" min="2026-12-19" max="2026-12-23" value={firmsStartDate} onChange={event => setFirmsStartDate(event.target.value)}/><label htmlFor="firms-end">To</label><input id="firms-end" type="date" min="2026-12-19" max="2026-12-23" value={firmsEndDate} onChange={event => setFirmsEndDate(event.target.value)}/><label htmlFor="firms-sensor">Satellite</label><select id="firms-sensor" value={firmsSatellite} onChange={event => setFirmsSatellite(event.target.value)}><option value="ALL">All sensors</option><option value="NOAA-20">NOAA-20</option><option value="NOAA-21">NOAA-21</option></select><label htmlFor="firms-confidence">Confidence</label><select id="firms-confidence" value={firmsConfidence} onChange={event => setFirmsConfidence(event.target.value)}><option value="ALL">All confidence</option><option value="H">High (H)</option><option value="N">Nominal (N)</option><option value="L">Low (L)</option><option value="UNKNOWN">Unknown</option></select><label htmlFor="firms-min-frp">Min FRP</label><input id="firms-min-frp" className="frp-filter" type="number" min="0" step="0.1" value={firmsMinFrp} onChange={event => setFirmsMinFrp(event.target.value)} title="Minimum fire radiative power in MW"/><button className="text-action" onClick={() => { setFirmsStartDate('2026-12-19'); setFirmsEndDate('2026-12-23'); setFirmsSatellite('ALL'); setFirmsConfidence('ALL'); setFirmsMinFrp('0'); mapRef.current?.flyTo({ center: [117, -2], zoom: 3.1 }) }}>Reset filters</button></div><section className="map-layout"><div className="panel map-panel"><div className="panel-head"><div><h2>Indonesia overview</h2><p>Acquired FIRMS VIIRS thermal-anomaly detections</p></div><div className="map-legend"><i className="firms-legend"/> FIRMS detections <i className="forecast-legend"/> Forecast preview</div></div><div className="map-canvas"><div ref={mapNode} className="maplibre-mount"/></div><div className="map-foot"><span><i className="firms-legend"/> {visibleFirmsFeatures.length.toLocaleString()} / {firmsData?.feature_count ?? '—'} FIRMS detections {firmsLoading ? '· updating' : ''}</span></div></div><aside className="panel summary-panel"><div className="panel-head"><div><h2>Snapshot</h2><p>Latest snapshot</p></div><span className="spark">✳</span></div><div className="metric"><span>FIRMS DETECTIONS</span><strong>{firmsData?.feature_count.toLocaleString() ?? '—'}</strong><small>Satellite detections</small></div><div className="sensor-summary"><div><i className="sensor-20-legend"/> NOAA-20 <b>{firmsData?.sensors['NOAA-20']?.toLocaleString() ?? '—'}</b></div><div><i className="sensor-21-legend"/> NOAA-21 <b>{firmsData?.sensors['NOAA-21']?.toLocaleString() ?? '—'}</b></div></div><div className="metric"><span>ACQUISITION WINDOW</span><strong className="date-value">19–23 Dec 2026</strong><small>Acquired data</small></div>{selectedHotspot && <div className="hotspot-detail"><div className="hotspot-detail-head"><b>Selected hotspot</b><div><button className="text-action" onClick={() => mapRef.current?.flyTo({ center: selectedHotspot.geometry.coordinates, zoom: 6, duration: 650 })}>Focus map</button><button className="text-action" onClick={() => setSelectedHotspot(null)}>Clear</button></div></div><span className="hotspot-sensor">{selectedHotspot.properties.satellite}</span><strong>{selectedHotspot.properties.acq_date} · {selectedHotspot.properties.acq_time.padStart(4, '0')} UTC</strong><dl><div><dt>Coordinates</dt><dd>{selectedHotspot.geometry.coordinates[1].toFixed(4)}, {selectedHotspot.geometry.coordinates[0].toFixed(4)}</dd></div><div><dt>Confidence</dt><dd>{selectedHotspot.properties.confidence || 'Not supplied'}</dd></div><div><dt>Fire radiative power</dt><dd>{selectedHotspot.properties.frp == null ? 'Not supplied' : `${selectedHotspot.properties.frp} MW`}</dd></div><div><dt>Day / night</dt><dd>{selectedHotspot.properties.daynight || 'Not supplied'}</dd></div></dl><small>Satellite thermal-anomaly detection.</small></div>}<div className="mini-warning">ⓘ &nbsp; Satellite hotspot detections are indicators for review.</div></aside></section><section className="panel manual-hotspot-panel"><div className="panel-head"><div><h2>Add hotspot locations</h2><p>Add a location and observation details to display it on the map.</p></div><span className="temporary-tag">MY LOCATIONS</span></div><div className="manual-hotspot-form manual-hotspot-form-rich">
<div className="manual-form-section"><h3>Location & observation time</h3><div className="manual-form-grid">
<label>Latitude<input type="number" min="-11" max="6" step="0.0001" placeholder="-0.5071" value={manualLatitude} onChange={event => setManualLatitude(event.target.value)}/></label>
<label>Longitude<input type="number" min="94" max="142" step="0.0001" placeholder="101.4478" value={manualLongitude} onChange={event => setManualLongitude(event.target.value)}/></label>
<label>Observation time<input type="datetime-local" value={manualRecordedAt} onChange={event => setManualRecordedAt(event.target.value)}/></label>
<label>Report source<select value={manualSource} onChange={event => setManualSource(event.target.value)}><option value="field_observation">Field observation</option><option value="community_report">Community report</option><option value="drone_observation">Drone observation</option><option value="other">Other</option></select></label>
</div></div>
<div className="manual-form-section"><h3>Hotspot details</h3><div className="manual-form-grid">
<label>Confidence<select value={manualConfidence} onChange={event => setManualConfidence(event.target.value)}><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option><option value="unknown">Unknown</option></select></label>
<label>Verification status<select value={manualStatus} onChange={event => setManualStatus(event.target.value)}><option value="unverified">Unverified</option><option value="pending">Pending review</option><option value="field_checked">Field checked</option><option value="false_alarm">Potential false alarm</option></select></label>
<label>FRP (MW)<input type="number" min="0" max="100000" step="0.1" placeholder="Opsional" value={manualFrp} onChange={event => setManualFrp(event.target.value)}/></label>
<label>Brightness temperature (K)<input type="number" min="150" max="500" step="0.1" placeholder="Opsional" value={manualBrightness} onChange={event => setManualBrightness(event.target.value)}/></label>
<label>Land cover<select value={manualLandCover} onChange={event => setManualLandCover(event.target.value)}><option value="unknown">Unknown</option><option value="forest">Forest</option><option value="peatland">Peatland</option><option value="plantation">Plantation</option><option value="agriculture">Agriculture</option><option value="grassland">Shrubland / grassland</option><option value="settlement">Settlement</option><option value="other">Other</option></select></label>
<label>Observation note<input type="text" maxLength={160} placeholder="e.g. Smoke seen near an access road..." value={manualNote} onChange={event => setManualNote(event.target.value)}/></label>
</div></div>
<div className="manual-form-section"><h3>Environmental conditions (optional)</h3><div className="manual-form-grid">
<label>Air temperature (°C)<input type="number" min="-10" max="60" step="0.1" value={manualAirTemperature} onChange={event => setManualAirTemperature(event.target.value)} placeholder="°C"/></label>
<label>Relative humidity (%)<input type="number" min="0" max="100" step="1" value={manualHumidity} onChange={event => setManualHumidity(event.target.value)} placeholder="0–100"/></label>
<label>Wind speed (m/s)<input type="number" min="0" max="100" step="0.1" value={manualWindSpeed} onChange={event => setManualWindSpeed(event.target.value)} placeholder="m/s"/></label>
<label>Wind direction (°)<input type="number" min="0" max="360" step="1" value={manualWindDirection} onChange={event => setManualWindDirection(event.target.value)} placeholder="0–360°"/></label>
<label>24-hour rainfall (mm)<input type="number" min="0" max="2000" step="0.1" value={manualRainfall} onChange={event => setManualRainfall(event.target.value)} placeholder="mm"/></label>
</div></div>
<button type="button" className="forecast-run-button" onClick={addTemporaryHotspot}>Add location</button></div>{manualPointError && <p className="catalog-error">{manualPointError}</p>}<div className="manual-hotspot-meta"><span>● {temporaryHotspots.length} saved locations</span><span>Saved in this browser session</span><button type="button" className="text-action" disabled={!temporaryHotspots.length} onClick={() => setTemporaryHotspots([])}>Clear all</button></div>{temporaryHotspots.length > 0 && <div className="manual-hotspot-list">{temporaryHotspots.map(point => <div key={point.id}><span><b>{point.note || 'User hotspot'} · {point.status.replaceAll('_',' ')}</b><small>{point.latitude.toFixed(4)}, {point.longitude.toFixed(4)} · {point.recordedAt || 'Time not supplied'} · {point.source.replaceAll('_',' ')}</small><small>{point.frp == null ? 'FRP —' : 'FRP ' + point.frp + ' MW'} · {point.confidence} confidence · {point.landCover}</small></span><button type="button" className="text-action" onClick={() => setTemporaryHotspots(current => current.filter(item => item.id !== point.id))}>Remove</button></div>)}</div>}<small className="catalog-footnote">User-entered details are shown separately from satellite detections.</small></section>
<section className="panel province-summary"><div className="panel-head"><div><h2>Hotspot detections by province</h2><p>Point-in-polygon assignment using geoBoundaries ADM1 (2017 reference boundaries); current map filters apply.</p></div><span className="source-status">SPATIAL SUMMARY</span></div>{provinceBoundaryError && <div className="catalog-message catalog-error">Province boundaries unavailable: {provinceBoundaryError}</div>}{!provinceBoundaries && !provinceBoundaryError && <div className="catalog-message">Loading province boundaries…</div>}{provinceBoundaries && <><div className="province-summary-meta">{provinceCounts.filter(item => item.count > 0).length} provinces with detections · {provinceCounts.reduce((sum, item) => sum + item.count, 0)} assigned detections</div><div className="province-bars">{provinceCounts.filter(item => item.count > 0).map(item => <button type="button" className={selectedProvince === item.name ? 'province-bar-row selected' : 'province-bar-row'} key={item.name} onClick={() => setSelectedProvince(item.name)} aria-pressed={selectedProvince === item.name}><span>{item.name}</span><div><i style={{ width: `${Math.max(2, item.count / Math.max(1, provinceCounts[0]?.count || 1) * 100)}%` }}/></div><b>{item.count}</b></button>)}</div>{selectedProvince && <div className="province-detail"><div className="province-detail-head"><b>{selectedProvince}</b><div><button className="text-action" onClick={() => { const boundary = provinceBoundaries?.features.find(feature => String(feature.properties.shapeName || feature.properties.shapeName_1 || feature.properties.name || 'Unknown province') === selectedProvince); if (boundary) mapRef.current?.fitBounds(provinceBounds(boundary), { padding: 55, maxZoom: 7, duration: 700 }) }}>Focus map</button><button className="text-action" onClick={() => setSelectedProvince('')}>Clear selection</button></div></div><div className="province-detail-metrics"><div><span>FILTERED DETECTIONS</span><strong>{selectedProvinceDetections.length}</strong></div><div><span>NOAA-20</span><strong>{selectedProvinceSensors.noaa20}</strong></div><div><span>NOAA-21</span><strong>{selectedProvinceSensors.noaa21}</strong></div></div><small>Breakdown reflects the active date, satellite, confidence, and minimum-FRP filters.</small><div className="province-detection-list"><div className="province-detection-list-head"><b>Recent detections</b><span>Latest {Math.min(10, selectedProvinceDetections.length)} of {selectedProvinceDetections.length}</span></div>{recentProvinceDetections.length === 0 ? <p className="province-empty">No detections match the current filters in this province.</p> : <div className="table-wrap"><table><thead><tr><th>DATE / UTC</th><th>SATELLITE</th><th>CONF.</th><th>FRP (MW)</th><th>DAY/NIGHT</th><th></th></tr></thead><tbody>{recentProvinceDetections.map((detection, index) => <tr key={`${detection.properties.acq_date}-${detection.properties.acq_time}-${detection.properties.satellite}-${index}`}><td>{detection.properties.acq_date}<small className="province-time">{detection.properties.acq_time.padStart(4, '0')}</small></td><td>{detection.properties.satellite}</td><td>{detection.properties.confidence || '—'}</td><td>{detection.properties.frp ?? '—'}</td><td>{detection.properties.daynight || '—'}</td><td><button type="button" className="province-detection-focus" onClick={() => { setSelectedHotspot(detection); mapRef.current?.flyTo({ center: detection.geometry.coordinates, zoom: Math.max(mapRef.current?.getZoom() || 0, 5.5), duration: 650 }) }}>Locate</button></td></tr>)}</tbody></table></div>}</div></div>}<small className="catalog-footnote">Some detections may not fall within a province boundary.</small></>}</section><section className="panel firms-records"><div className="panel-head"><div><h2>FIRMS satellite detections</h2><p>{selectedProvince ? `Province scope: ${selectedProvince}. ` : ''}{firmsData?.coverage_note || 'Acquired five-day sample only.'}</p></div><div className="firms-table-actions">{selectedProvince && <button type="button" className="text-action" onClick={() => setSelectedProvince('')}>Clear province scope</button>}<span className="source-status">SATELLITE DETECTIONS</span></div></div>
{firmsLoading && <div className="catalog-message">Loading FIRMS detections…</div>}
{firmsError && <div className="catalog-message catalog-error"><span>{firmsError}</span><button onClick={() => setFirmsRetry(value => value + 1)}>Retry</button></div>}
{!firmsLoading && !firmsError && firmsData && <><div className="firms-counts"><span>NOAA-20 <b>{selectedProvince ? selectedProvinceSensors.noaa20 : firmsData.sensors['NOAA-20'] ?? 0}</b></span><span>NOAA-21 <b>{selectedProvince ? selectedProvinceSensors.noaa21 : firmsData.sensors['NOAA-21'] ?? 0}</b></span><span>{selectedProvince ? 'PROVINCE' : 'VISIBLE'} <b>{firmsTableFeatures.length}</b></span><span>TOTAL SAMPLE <b>{firmsData.feature_count}</b></span></div><div className="table-wrap"><table><thead><tr><th>ACQUISITION DATE</th><th>TIME (UTC)</th><th>SATELLITE</th><th>CONFIDENCE</th><th>FRP (MW)</th><th>DAY/NIGHT</th><th></th></tr></thead><tbody>{firmsTablePageItems.map((feature, index) => <tr key={`${feature.properties.acq_date}-${feature.properties.acq_time}-${feature.properties.satellite}-${safeFirmsTablePage}-${index}`} className={isSameFirm(selectedHotspot, feature) ? 'firms-row-selected' : ''} tabIndex={0} aria-label={`Locate detection ${feature.properties.acq_date} ${feature.properties.acq_time} UTC, ${feature.properties.satellite}`} onClick={() => locateFirm(feature)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); locateFirm(feature) } }}><td>{feature.properties.acq_date}</td><td>{feature.properties.acq_time.padStart(4, '0')}</td><td>{feature.properties.satellite}</td><td>{feature.properties.confidence || '—'}</td><td>{feature.properties.frp ?? '—'}</td><td>{feature.properties.daynight || '—'}</td><td><button type="button" className="province-detection-focus" onClick={event => { event.stopPropagation(); locateFirm(feature) }}>Locate</button></td></tr>)}</tbody></table></div><div className="firms-pagination"><span>Showing {firmsTableFeatures.length ? safeFirmsTablePage * firmsTablePageSize + 1 : 0}–{Math.min((safeFirmsTablePage + 1) * firmsTablePageSize, firmsTableFeatures.length)} of {firmsTableFeatures.length}</span><div><button type="button" disabled={safeFirmsTablePage === 0} onClick={() => setFirmsTablePage(page => Math.max(0, page - 1))}>Previous</button><span>Page {safeFirmsTablePage + 1} / {firmsTablePageCount}</span><button type="button" disabled={safeFirmsTablePage >= firmsTablePageCount - 1} onClick={() => setFirmsTablePage(page => Math.min(firmsTablePageCount - 1, page + 1))}>Next</button></div></div><div className="catalog-footnote">Sorted by newest first. {selectedProvince ? 'Province-scoped' : 'Filtered'} detections from {firmsData.feature_count} acquired records. Satellite records are kept separate.</div></>}
</section></>}
{tab === 'Forecasting' && <ForecastingWorkspace temporaryHotspots={temporaryHotspots} readiness={forecastReadiness} loading={forecastLoading} error={forecastError} onRetry={() => setForecastRetry(value => value + 1)} />}
{tab === 'Forecast Insights' && <><div className="page-heading"><div><div className="eyebrow">OBSERVATION EXPLORATION <span>•</span> ACQUIRED FIRMS SAMPLE</div><h1>Forecast Insights</h1><p>Explore hotspot activity patterns and satellite observations across the available dates.</p></div></div>
{insightsLoading && <section className="panel catalog-message">Loading descriptive FIRMS insights…</section>}
{insightsError && <section className="panel catalog-error"><span>{insightsError}</span><button onClick={() => setInsightsRetry(value => value + 1)}>Retry</button></section>}
{firmsInsights && !insightsLoading && <><div className="horizon-grid insights-metrics"><div className="panel horizon"><span className="horizon-label">ACQUIRED DETECTIONS</span><b>{firmsInsights.total_detections.toLocaleString()}</b><small>NOAA-20 + NOAA-21 sample rows</small></div><div className="panel horizon"><span className="horizon-label">DATES WITH RECORDS</span><b>{firmsInsights.dates_with_records.length}</b><small>Only dates represented in CSV files</small></div><div className="panel horizon"><span className="horizon-label">MEAN FRP</span><b>{firmsInsights.mean_frp_mw == null ? '—' : firmsInsights.mean_frp_mw.toFixed(2)}</b><small>MW · records with valid FRP</small></div></div>
<section className="panel chart-panel"><div className="panel-head"><div><h2>Detections by acquisition date</h2><p>Counts of records in the acquired sample, split by satellite</p></div><span className="source-status">OBSERVED SAMPLE</span></div><div className="insights-daily">{firmsInsights.daily.map(day => <div className="insight-day" key={day.date}><span>{day.date.slice(5)}</span><div className="insight-bars"><i title={`NOAA-20: ${day.noaa20}`} style={{height: `${Math.max(3, day.noaa20 / Math.max(...firmsInsights.daily.map(d => d.detections), 1) * 100)}%`}}/><i title={`NOAA-21: ${day.noaa21}`} style={{height: `${Math.max(3, day.noaa21 / Math.max(...firmsInsights.daily.map(d => d.detections), 1) * 100)}%`}}/></div><b>{day.detections}</b></div>)}</div><div className="map-legend"><i className="firms-legend"/> NOAA-20 <i className="sensor-21-legend"/> NOAA-21</div></section>
<section className="insight-narrative-grid"><article className="panel insight-story"><span className="eyebrow">OBSERVATION SUMMARY</span><h2>What do the hotspot records show?</h2><p>{insightPeakDay ? `The highest number of detections was recorded on ${insightPeakDay.date}, with ${insightPeakDay.detections.toLocaleString()} satellite detections.` : 'There are no daily records to analyse yet.'} {insightFirstDay && insightLastDay ? `Detections at the beginning and end of the period were ${insightFirstDay.detections} and ${insightLastDay.detections}.` : ''}</p><p>{insightNoaa20 >= insightNoaa21 ? 'NOAA-20 contributed more records' : 'NOAA-21 contributed more records'} in this sample ({insightNoaa20.toLocaleString()} compared with {insightNoaa21.toLocaleString()}). This reflects satellite acquisition coverage, not a difference in fire activity.</p></article><article className="panel insight-story"><span className="eyebrow">DETECTION CHARACTERISTICS</span><h2>Intensity and acquisition time</h2><p>Mean FRP among records with valid values was {firmsInsights.mean_frp_mw == null ? 'not available' : `${firmsInsights.mean_frp_mw.toFixed(2)} MW`}. Most records were acquired during the {insightDayNight}; {firmsInsights.daynight.D.toLocaleString()} daytime dan {firmsInsights.daynight.N.toLocaleString()} nighttime.</p><p>FRP measures thermal energy observed by the satellite; it does not indicate burned area or community risk.</p><p>Weather and land conditions help explain why hotspot activity can vary. Higher air temperature can dry vegetation, while low soil moisture can make forest fuels easier to ignite. Rainfall generally replenishes moisture and can reduce short-term fire susceptibility. Wind can accelerate drying and carry embers into nearby vegetation.</p><p>These factors should be read together with satellite detections: a hotspot is a thermal anomaly, not confirmation of a wildfire. The daily spatial dataset includes air temperature, top-layer soil moisture and rainfall where source coverage is available; missing observations are not treated as zero.</p></article></section>
<section className="panel chart-panel"><div className="panel-head"><div><h2>Day and night distribution</h2><p>Acquisition time in FIRMS records</p></div></div><div className="firms-counts"><span>DAY <b>{firmsInsights.daynight.D}</b></span><span>NIGHT <b>{firmsInsights.daynight.N}</b></span><span>UNKNOWN <b>{firmsInsights.daynight.unknown}</b></span></div><div className="catalog-footnote">{firmsInsights.coverage_note}</div></section>
<section className="panel scenario whatif-panel"><div className="whatif-output-grid"><section className="panel whatif-output-map"><div className="panel-head"><div><h3>Scenario locations</h3><p>Added locations and the selected scenario location.</p></div><span className="source-status">USER INPUT</span></div><WhatIfMap points={temporaryHotspots} scenarioGrid={whatIfResult ? { grid_id: whatIfResult.grid_id, latitude: whatIfResult.centroid_lat, longitude: whatIfResult.centroid_lon, comparison: whatIfResult.comparison } : null}/></section></div><div className="scenario-copy"><span className="scenario-icon">◇</span><div><span className="eyebrow">WEATHER SCENARIO</span><h2>Explore a change in weather conditions</h2><p>Choose a location and observation period, then adjust temperature or rainfall to explore how estimated hotspot activity may change.</p></div></div><div className="whatif-controls"><div className="scenario-parameter-grid">
<label className="scenario-slider"><span>Latitude</span><input type="number" step="0.000001" min="-11.5" max="6.5" value={whatIfLatitude} onChange={event => setWhatIfLatitude(event.target.value)} /></label>
<label className="scenario-slider"><span>Longitude</span><input type="number" step="0.000001" min="94" max="142" value={whatIfLongitude} onChange={event => setWhatIfLongitude(event.target.value)} /></label>
<label className="scenario-slider"><span>Start date</span><input type="date" value={whatIfStartDate} min="2026-01-01" max="2026-12-17" onChange={event => setWhatIfStartDate(event.target.value)} /></label>
<label className="scenario-slider"><span>End date</span><input type="date" value={whatIfEndDate} min="2026-01-01" max="2026-12-17" onChange={event => setWhatIfEndDate(event.target.value)} /></label>
<label className="scenario-slider"><span>Scenario rainfall on final day <b>{whatIf.rainfall} mm</b></span><input type="range" min="0" max="200" step="1" value={whatIf.rainfall} onChange={event => setWhatIf(current => ({...current,rainfall:Number(event.target.value)}))}/></label>
<label className="scenario-slider"><span>Scenario temperature on final day <b>{whatIf.temperature} °C</b></span><input type="range" min="15" max="45" step="0.5" value={whatIf.temperature} onChange={event => setWhatIf(current => ({...current,temperature:Number(event.target.value)}))}/></label>
</div></div><section className="panel whatif-baseline-compare">
<div className="panel-head"><div><h3>Current conditions vs changed conditions</h3><p>The comparison uses hotspot and weather history at the selected location. Only temperature and rainfall on the final observation day are changed.</p></div><span className="source-status">{whatIfResult ? 'RERUN COMPLETE' : 'READY TO RUN'}</span></div>
<div className="whatif-run-actions"><button type="button" className="forecast-run-button" onClick={runWhatIf} disabled={whatIfBusy || !whatIfLatitude.trim() || !whatIfLongitude.trim()}>{whatIfBusy ? 'Calculating…' : 'Compare conditions'}</button><span className="catalog-footnote">Select 30–365 consecutive days with complete hotspot and weather records.</span></div>
{whatIfError && <div className="catalog-message catalog-error">{whatIfError}</div>}
{whatIfResult && <>
<div className="whatif-compare-columns"><div><b>Current conditions</b><strong>{whatIfResult.actual_final_day_inputs.temperature_c.toFixed(2)} °C</strong><small>Rainfall {whatIfResult.actual_final_day_inputs.rainfall_mm.toFixed(2)} mm on the final day</small></div><div><b>Scenario conditions</b><strong>{whatIfResult.scenario_final_day_inputs.temperature_c.toFixed(2)} °C</strong><small>Rainfall {whatIfResult.scenario_final_day_inputs.rainfall_mm.toFixed(2)} mm on the final day</small></div></div>
<div className="catalog-footnote">{whatIfResult.grid_id} · {whatIfResult.date_range[0]} → {whatIfResult.date_range[1]} · {whatIfResult.training_rows} daily rows</div>
<div className="table-wrap"><table><thead><tr><th>HORIZON</th><th>DATE</th><th>CURRENT CONDITIONS</th><th>SCENARIO</th><th>CHANGE</th></tr></thead><tbody>{whatIfResult.comparison.map(item => <tr key={item.horizon}><td>{item.horizon}</td><td>{item.target_date}</td><td>{item.baseline_prediction.toFixed(3)}</td><td>{item.scenario_prediction.toFixed(3)}</td><td>{item.absolute_change > 0 ? '+' : ''}{item.absolute_change.toFixed(3)}</td></tr>)}</tbody></table></div>

</>}
</section><button type="button" className="text-action" onClick={() => { setWhatIf(current => ({...current,rainfall:20,temperature:32})); setWhatIfResult(null); setWhatIfError('') }}>Reset scenario</button></section></>}</>}{
<section className="panel scenario whatif-panel advanced-whatif-panel">
  <div className="scenario-copy"><span className="scenario-icon">◇</span><div><span className="eyebrow">ADVANCED ENVIRONMENTAL SCENARIO</span><h2>Explore soil-moisture sensitivity</h2><p>A separate scenario path that adds top-layer soil moisture to the existing temperature and rainfall inputs. The Basic scenario above remains unchanged.</p></div></div>
  <div className="whatif-controls"><div className="scenario-parameter-grid">
    <label className="scenario-slider"><span>Scenario rainfall on final day <b>{advancedScenario.rainfall} mm</b></span><input type="range" min="0" max="200" step="1" value={advancedScenario.rainfall} onChange={event => setAdvancedScenario(current => ({...current,rainfall:Number(event.target.value)}))}/></label>
    <label className="scenario-slider"><span>Scenario temperature on final day <b>{advancedScenario.temperature} °C</b></span><input type="range" min="15" max="45" step="0.5" value={advancedScenario.temperature} onChange={event => setAdvancedScenario(current => ({...current,temperature:Number(event.target.value)}))}/></label>
    <label className="scenario-slider"><span>Top-layer soil moisture <b>{advancedScenario.soilMoisture.toFixed(2)} m³/m³</b></span><input type="range" min="0" max="0.6" step="0.01" value={advancedScenario.soilMoisture} onChange={event => setAdvancedScenario(current => ({...current,soilMoisture:Number(event.target.value)}))}/></label>
  </div></div>
  <section className="panel whatif-baseline-compare"><div className="panel-head"><div><h3>Advanced current vs changed conditions</h3><p>Uses the same selected location and date range as Basic, with soil moisture added as a third environmental input.</p></div><span className="source-status">{advancedResult ? 'RERUN COMPLETE' : 'READY TO RUN'}</span></div>
    <div className="whatif-run-actions"><button type="button" className="forecast-run-button" onClick={runAdvancedScenario} disabled={advancedBusy || !whatIfLatitude.trim() || !whatIfLongitude.trim()}>{advancedBusy ? 'Calculating…' : 'Run advanced scenario'}</button><span className="catalog-footnote">Requires complete FIRMS, temperature, rainfall and soil-moisture records for the selected period.</span></div>
    {advancedError && <div className="catalog-message catalog-error">{advancedError}</div>}
    {advancedResult && <><div className="whatif-compare-columns"><div><b>Current conditions</b><strong>{advancedResult.actual_final_day_inputs.temperature_c.toFixed(2)} °C</strong><small>Rainfall {advancedResult.actual_final_day_inputs.rainfall_mm.toFixed(2)} mm · Soil moisture {advancedResult.actual_final_day_inputs.soil_moisture.toFixed(3)} m³/m³</small></div><div><b>Advanced scenario</b><strong>{advancedResult.scenario_final_day_inputs.temperature_c.toFixed(2)} °C</strong><small>Rainfall {advancedResult.scenario_final_day_inputs.rainfall_mm.toFixed(2)} mm · Soil moisture {advancedResult.scenario_final_day_inputs.soil_moisture.toFixed(3)} m³/m³</small></div></div><div className="table-wrap"><table><thead><tr><th>HORIZON</th><th>DATE</th><th>CURRENT</th><th>ADVANCED SCENARIO</th><th>CHANGE</th></tr></thead><tbody>{advancedResult.comparison.map((item:any) => <tr key={item.horizon}><td>{item.horizon}</td><td>{item.target_date}</td><td>{item.baseline_prediction.toFixed(3)}</td><td>{item.scenario_prediction.toFixed(3)}</td><td>{item.absolute_change > 0 ? '+' : ''}{item.absolute_change.toFixed(3)}</td></tr>)}</tbody></table></div></>}
  </section>
  <button type="button" className="text-action" onClick={() => { setAdvancedScenario({rainfall:20,temperature:32,soilMoisture:0.25}); setAdvancedResult(null); setAdvancedError('') }}>Reset advanced scenario</button>
</section>
{tab === 'About' && <><div className="page-heading"><div><div className="eyebrow">PROJECT NOTES <span>•</span> TRANSPARENCY FIRST</div><h1>About KarhutlaGuard</h1><p>Learn about KarhutlaGuard, its data sources and forecasting approach.</p></div></div><section className="about-grid"><article className="panel about-card"><span className="about-icon">✳</span><h2>Purpose</h2><p>KarhutlaGuard is a prototype concept for making forest fire information easier to inspect. This build demonstrates interface structure and data status handling only.</p></article><article className="panel about-card"><span className="about-icon">◉</span><h2>Data provenance</h2><p>Satellite detections, weather inputs and forecast outputs are drawn from separate data sources. Data coverage and interpretation notes are described below.</p></article><article className="panel about-card"><span className="about-icon">⌁</span><h2>Forecast status</h2><p>The forecast estimates satellite hotspot detections at selected locations. It does not represent confirmed fires.</p></article></section><section className="panel about-architecture"><div className="panel-head"><div><span className="eyebrow">APPLICATION BLUEPRINT</span><h2>Application structure &amp; technology stack</h2><p>The same system architecture used on the landing page, covering the UI, API, research pipeline, runtime artifacts and deployment.</p></div><span className="source-status">SYSTEM ARCHITECTURE</span></div><figure className="architecture-image-frame"><img src="/architecture/karhutlaguard-architecture.svg" alt="KarhutlaGuard application structure and technology stack diagram" loading="lazy"/></figure></section><section className="panel about-benchmark"><div className="panel-head"><div><span className="eyebrow">MODEL EVALUATION</span><h2>Benchmark results</h2><p>Model size and mean test RMSE across the evaluated forecast horizons.</p></div><span className="source-status">CRC SPARSE · LSTM · RNN ELMAN</span></div><div className="about-benchmark-grid"><figure><figcaption>Parameter count by model size</figcaption><img src="/benchmarks/total_parameters_by_units.svg" alt="Model parameter count benchmark"/></figure><figure><figcaption>Short horizon · T+1</figcaption><img src="/benchmarks/rmse_t1.svg" alt="T plus 1 RMSE benchmark"/></figure><figure><figcaption>Mid horizon · T+3</figcaption><img src="/benchmarks/rmse_t3.svg" alt="T plus 3 RMSE benchmark"/></figure><figure><figcaption>Long horizon · T+7</figcaption><img src="/benchmarks/rmse_t7.svg" alt="T plus 7 RMSE benchmark"/></figure></div><div className="benchmark-method-note"><b>How to read the comparison</b> Lower RMSE indicates lower error in the evaluated test set. CRC Sparse has the smallest parameter footprint and performs strongly at T+1 and T+3 in these experiments; LSTM has the lower error at T+7. Results depend on dataset, configuration and horizon, and do not prove operational fire prediction.</div></section><section className="panel source-catalog"><div className="panel-head"><div><h2>Dataset source catalog</h2><p>Loaded from the backend provenance manifest · not a claim of model-ready coverage</p></div><span className="catalog-source">data/manifest.json</span></div>
{sourcesLoading && <div className="catalog-message">Loading dataset provenance…</div>}
{sourcesError && <div className="catalog-message catalog-error"><span>Could not load the source catalog: {sourcesError}</span><button onClick={() => { setSourcesLoaded(false); setSourcesError(''); setSourcesRetry(value => value + 1) }}>Retry</button></div>}
{!sourcesLoading && !sourcesError && sourcesLoaded && dataSources.length === 0 && <div className="catalog-message">The manifest contains no dataset records.</div>}
{!sourcesLoading && !sourcesError && dataSources.length > 0 && <div className="table-wrap"><table className="source-table"><thead><tr><th>DATASET</th><th>ACQUISITION STATUS</th><th>TEMPORAL COVERAGE</th><th>RESOLUTION</th><th>RECORDS</th></tr></thead><tbody>{dataSources.map(source => <tr key={source.name}><td><b>{source.name}</b><small>{source.source || source.product_version || source.path || 'Source details not listed'}</small>{source.caveats && <details><summary>Limitations</summary><p>{source.caveats}</p></details>}</td><td><span className="source-status">{sourceStatusLabel(source.status)}</span></td><td>{source.temporal_coverage || 'Not specified'}</td><td>{source.spatial_resolution || 'Not specified'}</td><td>{source.record_count == null ? '—' : source.record_count.toLocaleString()}</td></tr>)}</tbody></table></div>}
<div className="catalog-footnote">Acquired samples may be partial. Missing coverage is not zero activity; FIRMS thermal anomalies are not confirmed fires.</div></section><section className="panel limitations"><div><span className="eyebrow">DATA NOTES</span><h2>How to interpret the information</h2><p>Satellite thermal anomalies are indicators for further review, not confirmed fires. Forecast values estimate detections rather than fire probability or burned area.</p></div><div className="limit-tags"><span>ACQUIRED SATELLITE DATA</span><span>MODEL EVALUATION</span><span>FORECAST SCOPE</span><span>SCENARIO ASSUMPTIONS</span></div></section><div className="about-foot">Built for transparent prototyping <span>·</span> KarhutlaGuard MVP</div></>}
<footer>KarhutlaGuard <span>·</span> Forest intelligence <span className="footer-right">Understand the signal. Explore what comes next.</span></footer></div></main></div>
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
