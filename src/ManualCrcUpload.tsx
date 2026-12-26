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
  location_count?: number
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
const OPTIONAL = ['frp_mean_mw', 'temperature_c', 'humidity_pct', 'wind_speed_ms', 'rainfall_mm']
const REQUIRED = ['date', 'hotspot_count']
type CsvRow = Record<string, string | number | null>
type CsvSite = { id: string; latitude: number; longitude: number; rows: CsvRow[] }

function parseCsv(source: string, fallbackLatitude: number, fallbackLongitude: number): CsvSite[] {
  const lines = source.replace(/^\uFEFF/, '').trim().split(/\r?\n/)
  if (lines.length < 2) throw new Error('CSV belum memiliki baris data.')
  const headers = lines[0].split(',').map(value => value.trim())
  if (!REQUIRED.every(header => headers.includes(header))) throw new Error('Kolom wajib: date,hotspot_count.')
  const allowed = new Set([...REQUIRED, ...OPTIONAL, 'site_id', 'latitude', 'longitude'])
  const unknown = headers.filter(header => !allowed.has(header))
  if (unknown.length) throw new Error('Kolom tidak dikenal: ' + unknown.join(', '))
  const groups = new Map<string, { latitude: number; longitude: number; rows: CsvRow[] }>()
  lines.slice(1).filter(line => line.trim()).forEach((line, index) => {
    const values = line.split(',').map(value => value.trim())
    if (values.length !== headers.length) throw new Error('Jumlah kolom tidak konsisten pada baris ' + (index + 2) + '.')
    const raw = Object.fromEntries(headers.map((header, i) => [header, values[i]]))
    const id = raw.site_id || 'single-site'
    const latitude = raw.latitude === undefined || raw.latitude === '' ? fallbackLatitude : Number(raw.latitude)
    const longitude = raw.longitude === undefined || raw.longitude === '' ? fallbackLongitude : Number(raw.longitude)
    if (!Number.isFinite(latitude) || latitude < -11 || latitude > 6 || !Number.isFinite(longitude) || longitude < 94 || longitude > 142) {
      throw new Error('Koordinat lokasi tidak valid pada baris ' + (index + 2) + '.')
    }
    const group = groups.get(id) || { latitude, longitude, rows: [] }
    if (Math.abs(group.latitude - latitude) > 1e-6 || Math.abs(group.longitude - longitude) > 1e-6) {
      throw new Error('Koordinat harus konsisten untuk setiap site_id: ' + id)
    }
    const row: CsvRow = {}
    headers.filter(header => !['site_id', 'latitude', 'longitude'].includes(header)).forEach(header => {
      row[header] = header === 'date' ? raw[header] : raw[header] === '' ? null : Number(raw[header])
    })
    group.rows.push(row)
    groups.set(id, group)
  })
  if (!groups.size) throw new Error('CSV tidak memiliki baris data.')
  return [...groups.entries()].map(([id, site]) => ({ id, ...site }))
}

function buildSyntheticCsv() {
  const headers = ['site_id','latitude','longitude','date','hotspot_count','frp_mean_mw','temperature_c','humidity_pct','wind_speed_ms','rainfall_mm']
  const sites = [
    { id: 'Riau-Pekanbaru', lat: 0.5071, lon: 101.4478, base: 3, phase: 0 },
    { id: 'Kalimantan-Tengah', lat: -2.2100, lon: 113.9200, base: 5, phase: 7 },
    { id: 'Sumatera-Selatan', lat: -3.3194, lon: 103.9144, base: 2, phase: 13 },
  ]
  const rows = [headers.join(',')]
  const start = new Date('2026-08-01T00:00:00Z')
  for (const site of sites) {
    for (let day = 0; day < 45; day++) {
      const date = new Date(start.getTime() + day * 86400000).toISOString().slice(0,10)
      const dryPulse = Math.max(0, Math.sin((day + site.phase) / 7))
      const count = Math.max(0, Math.round(site.base + dryPulse * 7 + Math.sin(day * 0.73 + site.phase) * 2))
      const temperature = 28 + Math.sin((day + site.phase) / 8) * 3 + dryPulse * 1.5
      const humidity = Math.max(48, Math.min(92, 78 - dryPulse * 18 + Math.sin(day / 5) * 4))
      const rainfall = Math.max(0, 12 - dryPulse * 10 + Math.sin(day * 1.3 + site.phase) * 5)
      const wind = 1.5 + Math.max(0, Math.cos(day / 6 + site.phase)) * 2
      const frp = count ? 4 + count * 1.7 + dryPulse * 3 : 0
      rows.push([site.id,site.lat,site.lon,date,count,frp.toFixed(2),temperature.toFixed(2),humidity.toFixed(2),wind.toFixed(2),rainfall.toFixed(2)].join(','))
    }
  }
  return rows.join('\n')
}

export function ManualCrcUpload({ onResult }: { onResult: (result: ManualForecast | null) => void }) {
  const [file, setFile] = React.useState<File | null>(null)
  const [latitude, setLatitude] = React.useState('0.5071')
  const [longitude, setLongitude] = React.useState('101.4478')
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState('')
  const [result, setResult] = React.useState<ManualForecast | null>(null)

  const run = async (selectedFile = file) => {
    if (!selectedFile) return
    setBusy(true); setError(''); setResult(null); onResult(null)
    try {
      const sites = parseCsv(await selectedFile.text(), Number(latitude), Number(longitude))
      const outputs = []
      for (const site of sites) {
        const response = await fetch(API_BASE + '/api/forecast/manual', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ latitude: site.latitude, longitude: site.longitude, rows: site.rows }),
        })
        const payload = await response.json()
        if (!response.ok) throw new Error(site.id + ': ' + (payload.detail || 'Manual CRC API HTTP ' + response.status))
        outputs.push(payload as ManualForecast)
      }
      const combined: ManualForecast = {
        ...outputs[0],
        training_rows: outputs.reduce((sum, item) => sum + item.training_rows, 0),
        date_range: [outputs.reduce((min, item) => item.date_range[0] < min ? item.date_range[0] : min, outputs[0].date_range[0]), outputs.reduce((max, item) => item.date_range[1] > max ? item.date_range[1] : max, outputs[0].date_range[1])],
        predictions: outputs.flatMap(item => item.predictions),
        limitations: [...new Set(outputs.flatMap(item => item.limitations))],
        exogenous_assumption: 'Setiap lokasi dilatih terpisah menggunakan riwayatnya sendiri.',
        location_count: outputs.length,
      }
      setResult(combined); onResult(combined)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Gagal menjalankan CRC Sparse manual.')
    } finally { setBusy(false) }
  }

  const loadExample = () => {
    const sample = new File([buildSyntheticCsv()], 'karhutlaguard_synthetic_hotspot_example.csv', { type: 'text/csv' })
    setFile(sample); setError(''); setResult(null); onResult(null)
    void run(sample)
  }

  return <section className="panel forecast-run-panel">
    <div className="forecast-run-head"><div><h2>Forecast dari data hotspot pengguna</h2><p>Unggah CSV satu atau beberapa lokasi. Setiap lokasi dilatih terpisah oleh CRC Sparse; hasilnya digabungkan pada peta.</p></div><span className="source-status">SESSION ONLY</span></div>
    <div className="forecast-controls">
      <label>Dataset CSV<input type="file" accept=".csv,text/csv" onChange={event => { setFile(event.target.files?.[0] || null); setResult(null); onResult(null); setError('') }}/></label>
      <label>Latitude default<input type="number" min="-11" max="6" step="0.0001" value={latitude} onChange={event => setLatitude(event.target.value)}/></label>
      <label>Longitude default<input type="number" min="94" max="142" step="0.0001" value={longitude} onChange={event => setLongitude(event.target.value)}/></label>
      <button type="button" className="forecast-run-button" onClick={() => void run()} disabled={!file || busy}>{busy ? 'Training CRC per lokasi…' : 'Train & Forecast CSV'}</button>
      <button type="button" className="forecast-example-button" onClick={loadExample} disabled={busy}>{busy ? 'Menyiapkan contoh…' : 'CSV hotspot example · coba 3 lokasi'}</button>
      {file && <span className="forecast-result-meta">{file.name}</span>}
    </div>
    <p className="catalog-footnote">Wajib: <code>date,hotspot_count</code>. Untuk banyak lokasi, tambahkan <code>site_id,latitude,longitude</code>. Opsional: <code>frp_mean_mw,temperature_c,humidity_pct,wind_speed_ms,rainfall_mm</code>. Tiap lokasi harus memiliki 30–730 hari berurutan tanpa gap. Contoh sintetis berisi 3 lokasi × 45 hari dan langsung dijalankan; bukan data observasi nyata.</p>
    {error && <div className="catalog-message catalog-error">{error}</div>}
    {result && <>
      <div className="manual-scenario-summary"><strong>{result.training_rows}<small>total training rows</small></strong><strong>{result.location_count ?? 1}<small>lokasi dilatih</small></strong><strong>CRC Sparse<small>model per lokasi</small></strong></div>
      <div className="table-wrap"><table><thead><tr><th>LOKASI</th><th>HORIZON</th><th>TARGET DATE</th><th>ESTIMASI DETEKSI</th></tr></thead><tbody>{result.predictions.map((item,index) => <tr key={item.series_source + item.horizon + index}><td>{item.latitude.toFixed(3)}°, {item.longitude.toFixed(3)}°</td><td>{item.horizon}</td><td>{item.target_date}</td><td>{item.hotspot_count_prediction.toFixed(3)}</td></tr>)}</tbody></table></div>
      <p className="catalog-footnote">{result.exogenous_assumption} Hasil hanya memakai dataset pengguna, bukan snapshot nasional.</p>
    </>}
  </section>
}
