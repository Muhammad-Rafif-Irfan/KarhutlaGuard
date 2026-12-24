type LandingProps = { onStart: () => void }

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
            <span className="landing-note">Local prototype · Synthetic fixture only</span>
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
        <div className="benchmark-heading"><div><span className="landing-eyebrow">EVIDENCE BEFORE CLAIMS</span><h2 id="benchmark-title">Model benchmark</h2><p>Planned comparisons for the KarhutlaGuard task.</p></div><span className="benchmark-status">RESULTS UNAVAILABLE</span></div>
        <div className="benchmark-body">
          <div className="model-list">
            <div><span className="model-num">01</span><b>CRC Sparse</b><span className="model-role">Primary candidate</span><span className="model-state">PENDING</span></div>
            <div><span className="model-num">02</span><b>RNN Elman</b><span className="model-role">Planned baseline</span><span className="model-state">PENDING</span></div>
            <div><span className="model-num">03</span><b>LSTM</b><span className="model-role">Planned baseline</span><span className="model-state">PENDING</span></div>
          </div>
          <div className="benchmark-empty"><span className="benchmark-lock">⌁</span><div><b>No measured model results</b><p>Metrics will appear only after reproducible, chronological evaluation on the Indonesia grid-level task. No performance claims are available in this demo.</p></div></div>
        </div>
      </section>
      <footer className="landing-footer"><span>KARHUTLAGUARD <i>·</i> HACKATHON MVP</span><span>Prototype only · No operational forecasts</span></footer>
    </main>
  )
}
