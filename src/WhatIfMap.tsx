import React from 'react'
import maplibregl from 'maplibre-gl'

export type WhatIfPoint = {
  id: string
  latitude: number
  longitude: number
  note: string
  recordedAt: string
  source: string
  confidence: string
  frp: number | null
  brightness: number | null
  airTemperature: number | null
  humidity: number | null
  windSpeed: number | null
  windDirection: number | null
  rainfall24h: number | null
  landCover: string
  status: string
}

type ScenarioGrid = { grid_id: string; latitude: number; longitude: number; comparison: { horizon: string; baseline_prediction: number; scenario_prediction: number }[] }
type Props = { points: WhatIfPoint[]; scenarioGrid?: ScenarioGrid | null }

export function WhatIfMap({ points, scenarioGrid = null }: Props) {
  const node = React.useRef<HTMLDivElement>(null)
  const map = React.useRef<maplibregl.Map | null>(null)
  const [ready, setReady] = React.useState(false)

  React.useEffect(() => {
    if (!node.current || map.current) return
    const fallback: maplibregl.StyleSpecification = {
      version: 8,
      sources: {},
      layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e8efe9' } }],
    }
    const instance = new maplibregl.Map({
      container: node.current,
      style: 'https://tiles.openfreemap.org/styles/liberty',
      center: [117, -2],
      zoom: 3.1,
    })
    map.current = instance
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    let fallbackApplied = false
    instance.on('error', () => {
      if (!fallbackApplied) {
        fallbackApplied = true
        instance.setStyle(fallback)
      }
    })
    instance.on('load', () => {
      instance.addSource('whatif-points', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      instance.addSource('whatif-crc-grid', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      instance.addLayer({
        id: 'whatif-crc-grid-circle',
        type: 'circle',
        source: 'whatif-crc-grid',
        paint: {
          'circle-radius': 12,
          'circle-color': '#6d8d72',
          'circle-opacity': 0.96,
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 3,
        },
      })
      instance.on('click', 'whatif-crc-grid-circle', event => {
        const feature = event.features?.[0]
        if (!feature?.properties) return
        const p = feature.properties
        new maplibregl.Popup({ closeButton: true, maxWidth: '300px' })
          .setLngLat(event.lngLat)
          .setText(String(p.grid_id) + ' · Current conditions ' + String(p.baseline) + ' · Changed conditions ' + String(p.scenario))
          .addTo(instance)
      })
      instance.on('mouseenter', 'whatif-crc-grid-circle', () => { instance.getCanvas().style.cursor = 'pointer' })
      instance.on('mouseleave', 'whatif-crc-grid-circle', () => { instance.getCanvas().style.cursor = '' })
      instance.addLayer({
        id: 'whatif-points-circles',
        type: 'circle',
        source: 'whatif-points',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, 6, 7, 11],
          'circle-color': '#8b5bb5',
          'circle-opacity': 0.94,
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 2,
        },
      })
      instance.on('click', 'whatif-points-circles', event => {
        const feature = event.features?.[0]
        if (!feature?.properties) return
        const p = feature.properties
        new maplibregl.Popup({ closeButton: true, maxWidth: '280px' })
          .setLngLat(event.lngLat)
          .setText([
            String(p.note || 'Manual hotspot'),
            String(p.latitude) + ', ' + String(p.longitude),
            'Status: ' + String(p.status),
            'FRP: ' + String(p.frp ?? 'not supplied'),
          ].join(' · '))
          .addTo(instance)
      })
      instance.on('mouseenter', 'whatif-points-circles', () => { instance.getCanvas().style.cursor = 'pointer' })
      instance.on('mouseleave', 'whatif-points-circles', () => { instance.getCanvas().style.cursor = '' })
      setReady(true)
    })
    return () => {
      instance.remove()
      map.current = null
      setReady(false)
    }
  }, [])

  React.useEffect(() => {
    if (!ready || !map.current) return
    const features = points.map(point => ({
      type: 'Feature' as const,
      geometry: { type: 'Point' as const, coordinates: [point.longitude, point.latitude] as [number, number] },
      properties: {
        id: point.id,
        note: point.note || 'Manual hotspot',
        latitude: point.latitude.toFixed(4),
        longitude: point.longitude.toFixed(4),
        status: point.status.replaceAll('_', ' '),
        frp: point.frp == null ? null : point.frp + ' MW',
      },
    }))
    const source = map.current.getSource('whatif-points') as maplibregl.GeoJSONSource | undefined
    source?.setData({ type: 'FeatureCollection', features })
    if (features.length) {
      const bounds = new maplibregl.LngLatBounds()
      features.forEach(feature => bounds.extend(feature.geometry.coordinates))
      if (!bounds.isEmpty()) map.current.fitBounds(bounds, { padding: 55, maxZoom: 8, duration: 500 })
    }
  }, [points, ready])

  React.useEffect(() => {
    if (!ready || !map.current) return
    const source = map.current.getSource('whatif-crc-grid') as maplibregl.GeoJSONSource | undefined
    const comparison = scenarioGrid?.comparison || []
    const t1 = comparison.find(item => item.horizon === 'T+1')
    const features = scenarioGrid ? [{
      type: 'Feature' as const,
      geometry: { type: 'Point' as const, coordinates: [scenarioGrid.longitude, scenarioGrid.latitude] as [number, number] },
      properties: { grid_id: scenarioGrid.grid_id, baseline: t1?.baseline_prediction.toFixed(3) ?? '—', scenario: t1?.scenario_prediction.toFixed(3) ?? '—' },
    }] : []
    source?.setData({ type: 'FeatureCollection', features })
    if (scenarioGrid && map.current) map.current.flyTo({ center: [scenarioGrid.longitude, scenarioGrid.latitude], zoom: 6, duration: 550 })
  }, [scenarioGrid, ready])

  return <div className="whatif-map-shell">
    <div className="whatif-map-canvas"><div ref={node} className="maplibre-mount" /></div>
    <div className="whatif-map-legend"><i /> Manual observation points <span>{points.length} mapped</span><i className="whatif-crc-legend" /> CRC scenario grid <span>{scenarioGrid ? scenarioGrid.grid_id : "not selected"}</span></div>
  </div>
}
