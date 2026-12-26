import React from 'react'

type Horizon = 'T+1' | 'T+3' | 'T+7'
export type ManualPrediction = {
  horizon: Horizon
  target_date: string
  hotspot_count_prediction: number
  latitude: number
  longitude: number
  series_source: string
}
export type ManualForecast = {
  status: string
  operational: boolean
  model: string
  model_version: string
  training_rows: number
  date_range: string[]
  feature_columns: string[]
  exogenous_assumption: string
  predictions: ManualPrediction[]
  limitations: string[]
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
const OPTIONAL = ['frp_mean_mw', 'temperature_c', 'humidity_pct', 'wind_speed_ms', 'rainfall_mm']

function parseCsv(source: string) {
  const lines = source.replace(/^\uFEFF/, '').trim().split(/\r?\n/)
  if (lines.length < 2) throw new Error('CSV belum memiliki baris data.')
  const headers = lines[0].split(',').map(value => value.trim())
  if (!headers.includes('date') || !headers.includes('hotspot_count')) {
    throw new Error('Kolom wajib: date,hotspot_count.')
  }
  const allowed = new Set(['date', 'hotspot_count', ...OPTIONAL])
  const unknown = headers.filter(header => !allowed.has(header))
  if (unknown.length) throw new Error('Kolom tidak dikenal: ' + unknown.join(', '))
  return lines.slice(1).filter(line => line.trim()).map((line, index) => {
    const values = line.split(',').map(value => value.trim())
    if (values.length !== headers.length) throw new Error('Jumlah kolom tidak konsisten pada baris ' + (index + 2) + '.')
    const row: Record<string, string | number | null> = {}
    headers.forEach((header, i) => {
      if (header === 'date') row[header] = values[i]
      else row[header] = values[i] === '' ? null : Number(values[i])
    })
    return row
  })
}

export function ManualCrcUpload({ onResult }: { onResult: (result: ManualForecast | null) => void }) {
  const [file, setFile] = React.useState<File | null>(null)
  const [latitude, setLatitude] = React.useState('-0.5071')
  const [longitude, setLongitude] = React.useState('101.4478')
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState('')
  const [result, setResult] = React.useState<ManualForecast | null>(null)

  const run = async () => {
    if (!file) return
    setBusy(true); setError(''); setResult(null); onResult(null)
    try {
      const rows = parseCsv(await file.text())
      const response = await fetch(API_BASE + '/api/forecast/manual', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ latitude: Number(latitude), longitude: Number(longitude), rows }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Manual CRC API HTTP ' + response.status)
      setResult(payload as ManualForecast); onResult(payload as ManualForecast)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal menjalankan CRC Sparse manual.')
    } finally { setBusy(false) }
  }

  return <section className="panel forecast-run-panel">
    <div className="forecast-run-head"><div><h2>Temporal Dataset Forecast · CRC Sparse Manual</h2><p>Unggah satu seri waktu harian. Model dilatih hanya dari CSV ini, terpisah dari snapshot nasional.</p></div><span className="source-status">SESSION ONLY</span></div>
    <div className="forecast-controls">
      <label>Dataset CSV<input type="file" accept=".csv,text/csv" onChange={event => { setFile(event.target.files?.[0] || null); setResult(null); onResult(null); setError('') }} /></label>
      <label>Latitude<input type="number" min="-11" max="6" step="0.0001" value={latitude} onChange={event => setLatitude(event.target.value)} /></label>
      <label>Longitude<input type="number" min="94" max="142" step="0.0001" value={longitude} onChange={event => setLongitude(event.target.value)} /></label>
      <button type="button" className="forecast-run-button" onClick={run} disabled={!file || busy}>{busy ? 'Training CRC Sparse…' : 'Train & Forecast Manual CSV'}</button>
      {file && <span className="forecast-result-meta">{file.name}</span>}
    </div>
    <p className="catalog-footnote">Wajib: <code>date,hotspot_count</code>. Opsional: <code>frp_mean_mw,temperature_c,humidity_pct,wind_speed_ms,rainfall_mm</code>. Minimal 30 dan maksimal 730 baris harian berurutan tanpa gap. Jangan mengisi hari tanpa data dengan nol. <a href="/templates/manual_crc_dataset_template.csv" download>Download template CSV</a>.</p>
    {error && <div className="catalog-message catalog-error">{error}</div>}
    {result && <>
      <div className="manual-scenario-summary"><strong>{result.training_rows}<small>training rows</small></strong><strong>{result.date_range[0]} → {result.date_range[1]}<small>dataset range</small></strong><strong>CRC Sparse<small>manual model</small></strong></div>
      <div className="table-wrap"><table><thead><tr><th>HORIZON</th><th>TARGET DATE</th><th>ESTIMATED DETECTIONS</th></tr></thead><tbody>{result.predictions.map(item => <tr key={item.horizon}><td>{item.horizon}</td><td>{item.target_date}</td><td>{item.hotspot_count_prediction.toFixed(4)}</td></tr>)}</tbody></table></div>
      <p className="catalog-footnote">{result.exogenous_assumption} Hasil hanya memakai dataset manual, bukan data nasional.</p>
    </>}
  </section>
}
