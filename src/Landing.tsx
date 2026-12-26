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
            <p>We compare compact reservoir computing with recurrent neural-network baselines to understand the trade-off between model efficiency and forecast accuracy—not to claim one model wins in every situation.</p>
          </div>
          <span className="benchmark-status">EXPERIMENTAL RESULTS</span>
        </div>
        <div className="benchmark-story">
          <span className="benchmark-kicker">WHAT THIS MEANS IN PRACTICE</span>
          <h3>A lighter model can still deliver useful signal—when the forecast horizon fits.</h3>
          <p>Across the benchmark configurations shown below, CRC Sparse consistently keeps parameter counts low and records lower RMSE in the tested T+1 and T+3 comparisons. At T+7, LSTM has the lower RMSE. That difference matters: model choice should follow the decision window and the evidence, not a single headline score.</p>
        </div>
        <div className="benchmark-overview">
          <article><span className="benchmark-kicker">MODEL SIZE</span><strong>CRC Sparse is the lightest</strong><p>Fewer parameters can mean a smaller model footprint and a more efficient option to evaluate, especially when resources are limited.</p></article>
          <article><span className="benchmark-kicker">T+1 &amp; T+3</span><strong>Lower error in shorter horizons</strong><p>In these experiments, CRC Sparse has the lowest RMSE at both short horizons—useful evidence for near-term monitoring workflows.</p></article>
          <article><span className="benchmark-kicker">T+7</span><strong>Performance depends on horizon</strong><p>LSTM performs better in the displayed T+7 comparison. Longer forecast windows can change which architecture is the better fit.</p></article>
        </div>
        <div className="benchmark-chart-grid">
          {benchmarkCharts.map((chart, index) => (
            <figure className={index === 0 ? 'benchmark-chart benchmark-chart-wide' : 'benchmark-chart'} key={chart.src}>
              <figcaption><div><b>{chart.title}</b><span>{chart.caption}</span></div><span className="chart-index">0{index + 1}</span></figcaption>
              <img src={chart.src} alt={chart.title + ' benchmark chart'} loading={index === 0 ? 'eager' : 'lazy'} />
            </figure>
          ))}
        </div>
        <div className="benchmark-method-note"><b>Read the evidence, not just the headline.</b> These plots summarize the supplied benchmark experiments across tested datasets and configurations. RMSE measures forecast error; parameter counts describe model size. They do not establish performance on live national data, and the results should not be interpreted as proof of operational fire prediction.</div>
      </section>
      <footer className="landing-footer"><span>KARHUTLAGUARD <i>·</i> HACKATHON MVP</span><span>Prototype only · No operational forecasts</span></footer>
    </main>
  )
}
