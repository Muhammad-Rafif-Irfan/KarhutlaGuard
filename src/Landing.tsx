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
        <div className="landing-visual" aria-label="Illustrative synthetic dashboard preview">
          <div className="visual-top"><span><i /> SYNTHETIC PREVIEW</span><span>INDONESIA · SCHEMATIC</span></div>
          <div className="visual-map">
            <div className="visual-grid-lines" />
            <div className="visual-island visual-sumatra" /><div className="visual-island visual-java" />
            <div className="visual-island visual-borneo" /><div className="visual-island visual-sulawesi" />
            <div className="visual-island visual-papua" />
            <i className="visual-point p1"/><i className="visual-point p2"/><i className="visual-point p3"/>
            <span className="visual-label label-sumatra">SUMATRA</span><span className="visual-label label-borneo">KALIMANTAN</span>
            <span className="visual-label label-papua">PAPUA</span>
            <div className="visual-warning">Illustrative geometry · not a geographic data layer</div>
          </div>
          <div className="visual-bottom"><div><span>LIVE FIRMS</span><b>Not connected</b></div><div><span>FORECAST</span><b>Unavailable</b></div><div><span>HORIZONS</span><b>Pending validation</b></div></div>
        </div>
      </section>

      <section className="landing-benchmark" aria-labelledby="benchmark-title">
        <div className="benchmark-heading">
          <div><span className="landing-eyebrow">RESEARCH SNAPSHOT · MODEL COMPARISON</span><h2 id="benchmark-title">What the benchmarks tell us</h2>
            <p>Experiments compare model size and forecasting error across different reservoir / hidden-unit sizes.</p>
          </div>
          <span className="benchmark-status">EXPERIMENTAL RESULTS</span>
        </div>
        <div className="benchmark-overview">
          <article><span className="benchmark-kicker">MODEL SIZE</span><strong>CRC Sparse is the lightest</strong><p>Across the tested unit sizes, CRC Sparse uses substantially fewer parameters than RNN Elman and LSTM.</p></article>
          <article><span className="benchmark-kicker">T+1 &amp; T+3</span><strong>Lower error in shorter horizons</strong><p>CRC Sparse records the lowest RMSE throughout the displayed T+1 and T+3 comparisons.</p></article>
          <article><span className="benchmark-kicker">T+7</span><strong>Performance depends on horizon</strong><p>LSTM has lower RMSE than CRC Sparse in the T+7 results. No single model leads at every horizon.</p></article>
        </div>
        <div className="benchmark-chart-grid">
          {benchmarkCharts.map((chart, index) => (
            <figure className={index === 0 ? 'benchmark-chart benchmark-chart-wide' : 'benchmark-chart'} key={chart.src}>
              <figcaption><div><b>{chart.title}</b><span>{chart.caption}</span></div><span className="chart-index">0{index + 1}</span></figcaption>
              <img src={chart.src} alt={chart.title + ' benchmark chart'} loading={index === 0 ? 'eager' : 'lazy'} />
            </figure>
          ))}
        </div>
        <p className="benchmark-method-note">These plots summarize the supplied benchmark experiments. They are research comparisons, not proof of operational forecasting performance on live national data; results should be interpreted within the tested datasets and configurations.</p>
      </section>
      <footer className="landing-footer"><span>KARHUTLAGUARD <i>·</i> HACKATHON MVP</span><span>Prototype only · No operational forecasts</span></footer>
    </main>
  )
}
