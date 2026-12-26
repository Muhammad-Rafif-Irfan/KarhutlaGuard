type LandingProps = { onStart: () => void }

const benchmarkCharts = [
  { src: '/benchmarks/total_parameters_by_units.svg', title: 'Model size by unit count', caption: 'Total trainable and fixed parameters · logarithmic scale' },
  { src: '/benchmarks/rmse_t1.svg', title: 'Short-term forecast · T+1', caption: 'Mean test RMSE (log1p)' },
  { src: '/benchmarks/rmse_t3.svg', title: 'Mid-term forecast · T+3', caption: 'Mean test RMSE (log1p)' },
  { src: '/benchmarks/rmse_t7.svg', title: 'Longer-term forecast · T+7', caption: 'Mean test RMSE (log1p)' },
]

export function Landing({ onStart }: LandingProps) {
  return (
    <main className="landing-page">
      <header className="landing-header">
        <a className="landing-brand" href="#top" aria-label="KarhutlaGuard home">
          <span className="landing-brand-mark">K</span>
          <span>karhutla<span className="landing-brand-light">guard</span></span>
        </a>
        <span className="landing-mode"><i /> HACKATHON DEMO · NOT OPERATIONAL</span>
      </header>

      <section className="landing-hero" id="top">
        <div className="landing-copy">
          <span className="landing-eyebrow"><i /> FOREST FIRE INTELLIGENCE · INDONESIA</span>
          <h1>Forest fire intelligence, <em>with transparency built in.</em></h1>
          <p>Explore a prototype for monitoring satellite hotspot detections, reviewing grid-based forecasts, and understanding what the model can—and cannot—say.</p>
          <div className="landing-actions">
            <button className="start-demo" onClick={onStart}>Start Demo <span aria-hidden="true">↗</span></button>
            <span className="landing-note">Research prototype · Evidence-led preview</span>
          </div>
          <div className="landing-principle"><span>01</span> Observed detections <b>→</b> grid forecasts <b>→</b> explainable context</div>
        </div>
        <div className="landing-visual landing-forest-visual" aria-label="Aerial forest canopy and satellite sensing illustration">
          <div className="forest-art-top"><span><i/> FOREST INTELLIGENCE</span><span>INDONESIA · REMOTE SENSING</span></div>
          <div className="forest-art-scene"><div className="forest-canopy canopy-back"/><div className="forest-canopy canopy-mid"/><div className="forest-canopy canopy-front"/><div className="forest-river"/><div className="forest-grid-overlay"/><div className="satellite-orbit"/><div className="satellite-mark">✦</div><i className="forest-signal signal-one"/><i className="forest-signal signal-two"/><i className="forest-signal signal-three"/><span className="forest-coordinate">0.5071° N · 101.4478° E</span><span className="forest-scene-caption">Satellite signals · spatial context · forecast horizons</span></div>
          <div className="forest-art-bottom"><span>OBSERVE</span><b>VIIRS hotspot signals</b><span>ANALYSE</span><b>CRC Sparse outlook</b></div>
        </div>
      </section>

      <section className="landing-purpose" aria-labelledby="purpose-title">
        <div className="purpose-copy">
          <span className="landing-eyebrow">WHY KARHUTLAGUARD</span>
          <h2 id="purpose-title">From satellite signals to clearer decisions.</h2>
          <p>KarhutlaGuard brings forest-fire information into one accessible workspace—helping users explore where thermal anomalies are detected, inspect spatial patterns, and review short-range model estimates with their data limitations in view.</p>
        </div>
        <div className="purpose-points">
          <article><span>01 · OBSERVE</span><b>See the signals</b><p>Explore acquired VIIRS hotspot detections and their source context.</p></article>
          <article><span>02 · ANTICIPATE</span><b>Explore the outlook</b><p>Review CRC Sparse estimates across T+1, T+3, and T+7 horizons.</p></article>
          <article><span>03 · UNDERSTAND</span><b>Keep evidence visible</b><p>See coverage gaps, model comparisons, and what the prototype cannot conclude.</p></article>
        </div>
      </section>

      <section className="landing-benchmark" aria-labelledby="benchmark-title">
        <div className="benchmark-heading">
          <div><span className="landing-eyebrow">RESEARCH SNAPSHOT · MODEL COMPARISON</span><h2 id="benchmark-title">What the benchmarks tell us</h2>
            <p>KarhutlaGuard places CRC Sparse at the center of its forecasting workflow: a compact reservoir-computing approach evaluated against LSTM and RNN Elman to make the efficiency–accuracy trade-off visible. The goal is a lean, interpretable research path—not a claim that one architecture wins every horizon.</p>
          </div>
          <span className="benchmark-status">EXPERIMENTAL RESULTS</span>
        </div>
        <div className="benchmark-story">
          <span className="benchmark-kicker">WHAT THIS MEANS IN PRACTICE</span>
          <h3>CRC Sparse is the lightweight engine behind KarhutlaGuard’s forecast preview.</h3>
          <p>Why CRC Sparse? Its sparse reservoir keeps the model footprint substantially smaller than the recurrent neural-network baselines across the tested unit sizes. In the displayed experiments, it also records the lowest RMSE at T+1 and T+3. At T+7, LSTM has the lower RMSE. KarhutlaGuard therefore uses CRC Sparse as its lightweight forecasting approach while keeping the comparison visible: compact model size is a practical advantage, and forecast quality still depends on the horizon.</p>
        </div>
        <div className="benchmark-overview">
          <article><span className="benchmark-kicker">MODEL SIZE</span><strong>CRC Sparse is the lightest</strong><p>CRC Sparse is the primary forecasting approach in this prototype. Its much smaller parameter footprint makes it a compelling option to explore when compute and deployment resources matter.</p></article>
          <article><span className="benchmark-kicker">T+1 &amp; T+3</span><strong>Lower error in shorter horizons</strong><p>CRC Sparse records the lowest RMSE in the displayed T+1 and T+3 comparisons, supporting its role as the prototype’s near-term forecasting engine.</p></article>
          <article><span className="benchmark-kicker">T+7</span><strong>Performance depends on horizon</strong><p>The T+7 result favors LSTM. This is why KarhutlaGuard shows the trade-off openly instead of presenting CRC Sparse as universally superior.</p></article>
        </div>
        <div className="benchmark-chart-grid">
          {benchmarkCharts.map((chart, index) => (
            <figure className={index === 0 ? 'benchmark-chart benchmark-chart-wide' : 'benchmark-chart'} key={chart.src}>
              <figcaption><div><b>{chart.title}</b><span>{chart.caption}</span></div><span className="chart-index">0{index + 1}</span></figcaption>
              <img src={chart.src} alt={chart.title + ' benchmark chart'} loading={index === 0 ? 'eager' : 'lazy'} />
            </figure>
          ))}
        </div>
        <div className="benchmark-method-note"><b>Built around a lean forecasting approach. Validated with transparent comparisons.</b> CRC Sparse is the selected forecasting engine for this prototype because its sparse reservoir keeps parameter counts low while showing competitive short-horizon results in the displayed experiments. RMSE measures forecast error; parameter counts describe model size. The T+7 comparison favors LSTM, and these experiments do not establish performance on live national data or prove operational fire prediction.</div>
      </section>
      <section className="landing-architecture" aria-labelledby="architecture-title">
        <div className="benchmark-heading"><div><span className="landing-eyebrow">PRODUCT BLUEPRINT · TECHNOLOGY STACK</span><h2 id="architecture-title">A clear path from data to insight.</h2><p>The interface connects acquired satellite and environmental data to a Python API, then presents spatial observations and CRC Sparse forecast outputs in an interactive map workspace.</p></div><span className="benchmark-status">SYSTEM OVERVIEW</span></div>
        <div className="landing-architecture-flow">
          <div className="landing-arch-stage"><div className="landing-stage-index">01</div><div className="landing-stage-content"><span>DATA ACQUISITION &amp; STORAGE</span><b>Earth observation and environmental inputs</b><p>VIIRS FIRMS thermal-anomaly detections · ERA5-Land daily variables · administrative boundary data · 5 km analysis grid</p><div className="landing-stage-tags"><em>Satellite observations</em><em>Temperature · soil moisture · rainfall</em><em>Spatial reference layers</em></div></div><aside className="landing-stage-side">SOURCE<br/>LAYER</aside></div>
          <div className="landing-flow-link"><i/> <span>Acquisition · validation · temporal alignment · spatial aggregation</span> <i/></div>
          <div className="landing-arch-stage"><div className="landing-stage-index">02</div><div className="landing-stage-content"><span>DATA &amp; API SERVICES</span><b>Python processing · FastAPI</b><p>Dataset installation and validation, grid-based queries, provenance metadata, forecast readiness and manual scenario endpoints.</p><div className="landing-stage-tags"><em>Spatial preprocessing</em><em>REST API</em><em>Data provenance</em></div></div><aside className="landing-stage-side">SERVICE<br/>LAYER</aside></div>
          <div className="landing-flow-link"><i/> <span>Spatial records and validated feature sequences</span> <i/></div>
          <div className="landing-arch-columns">
            <div className="landing-arch-stage model-stage"><div className="landing-stage-index">03A</div><div className="landing-stage-content"><span>FORECAST ENGINE</span><b>CRC Sparse reservoir model</b><p>Feature sequence → sparse reservoir state → readout → recursive multi-step output.</p><div className="landing-stage-tags"><em>T+1</em><em>T+3</em><em>T+7</em></div></div></div>
            <div className="landing-arch-stage ui-stage"><div className="landing-stage-index">03B</div><div className="landing-stage-content"><span>WEB APPLICATION</span><b>React · TypeScript · Vite</b><p>MapLibre GL layers, filters, selected detections, forecast overlays, insights and About documentation.</p><div className="landing-stage-tags"><em>Interactive maps</em><em>Charts &amp; tables</em><em>Manual CSV workflow</em></div></div></div>
          </div>
          <div className="landing-flow-link"><i/> <span>API responses · forecast outputs · map rendering</span> <i/></div>
          <div className="landing-arch-stage landing-arch-output"><div className="landing-stage-index">04</div><div className="landing-stage-content"><span>DEPLOYMENT &amp; USER EXPERIENCE</span><b>KarhutlaGuard workspace</b><p>Forest Fire Map · Forecasting · Forecast Insights · About, delivered through the deployed frontend and backend services.</p><div className="landing-stage-tags"><em>GitHub Actions CI</em><em>Render hosting</em><em>Research preview</em></div></div><aside className="landing-stage-side">OUTPUT</aside></div>
        </div>
        <div className="landing-stack-list"><span>React 19</span><span>TypeScript</span><span>Vite</span><span>MapLibre GL</span><span>FastAPI</span><span>Python</span><span>CRC Sparse</span><span>GitHub Actions</span><span>Render</span></div>
      </section>
      <footer className="landing-footer"><span>KARHUTLAGUARD <i>·</i> HACKATHON MVP</span><span>Prototype only · No operational forecasts</span></footer>
    </main>
  )
}
