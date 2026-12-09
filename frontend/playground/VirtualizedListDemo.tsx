import { Profiler, useState, type ProfilerOnRenderCallback } from 'react'

const ROW_COUNT = 10_000
const ROW_HEIGHT = 42
const VIEWPORT_HEIGHT = 360
const OVERSCAN = 5

const rows = Array.from({ length: ROW_COUNT }, (_, index) => ({
  id: index + 1,
  title: `Playground item ${String(index + 1).padStart(5, '0')}`,
  description: `Virtualized row ${index + 1} of ${ROW_COUNT}`,
}))

const styles = `
  .virtual-list-demo {
    width: min(680px, calc(100% - 48px));
    margin: 0 auto 48px;
    padding: 23px;
    border: 1px solid #e4e6dc;
    border-radius: 12px;
    color: #30352d;
    background: #fdfdfb;
    box-shadow: 0 12px 32px rgb(46 57 43 / 4%);
    font-family: var(--font-body, 'Segoe UI', sans-serif);
  }
  .virtual-list-demo h2 {
    margin: 8px 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 19px;
    font-weight: 600;
  }
  .virtual-list-demo > p { color: #74786d; font-size: 12px; line-height: 1.6; }
  .virtual-list-metrics {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    margin: 14px 0 8px;
    color: #777a71;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
  }
  .virtual-list-scroll {
    height: ${VIEWPORT_HEIGHT}px;
    overflow: auto;
    border: 1px solid #e4e6dc;
    border-radius: 7px;
    background: #fafaf7;
    overscroll-behavior: contain;
    scrollbar-gutter: stable;
  }
  .virtual-list-row {
    display: flex;
    height: ${ROW_HEIGHT}px;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 0 12px;
    border-bottom: 1px solid #edeee8;
    color: #424a3e;
    font-size: 11px;
  }
  .virtual-list-row span { color: #92958b; font-family: var(--font-mono, Consolas, monospace); font-size: 9px; }
  .virtual-list-spacer { pointer-events: none; }
  @media (max-width: 520px) {
    .virtual-list-demo { width: calc(100% - 32px); padding: 17px; }
  }
`

const logProfilerRender: ProfilerOnRenderCallback = (
  id,
  phase,
  actualDuration,
  baseDuration,
) => {
  console.info(
    `[React Profiler] ${id} ${phase}: actual ${actualDuration.toFixed(2)}ms, base ${baseDuration.toFixed(2)}ms`,
  )
}

function VirtualizedRows() {
  const [scrollTop, setScrollTop] = useState(0)
  const firstVisible = Math.floor(scrollTop / ROW_HEIGHT)
  const startIndex = Math.max(0, firstVisible - OVERSCAN)
  const visibleCount = Math.ceil(VIEWPORT_HEIGHT / ROW_HEIGHT) + OVERSCAN * 2
  const endIndex = Math.min(rows.length, startIndex + visibleCount)
  const visibleRows = rows.slice(startIndex, endIndex)
  const topSpace = startIndex * ROW_HEIGHT
  const bottomSpace = (rows.length - endIndex) * ROW_HEIGHT

  return (
    <>
      <div className="virtual-list-metrics" aria-live="polite">
        <span>Total data rows: {rows.length.toLocaleString()}</span>
        <span>
          Rendered DOM rows: {visibleRows.length} / {rows.length.toLocaleString()}
        </span>
      </div>
      <div
        className="virtual-list-scroll"
        onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}
        role="list"
        aria-label="Virtualized 10,000 item list"
        tabIndex={0}
      >
        <div
          aria-hidden="true"
          className="virtual-list-spacer"
          style={{ height: topSpace }}
        />
        {visibleRows.map((row) => (
          <div
            className="virtual-list-row"
            key={row.id}
            role="listitem"
            aria-posinset={row.id}
            aria-setsize={rows.length}
          >
            <strong>{row.title}</strong>
            <span>#{row.id}</span>
          </div>
        ))}
        <div
          aria-hidden="true"
          className="virtual-list-spacer"
          style={{ height: bottomSpace }}
        />
      </div>
    </>
  )
}

function VirtualizedListDemo() {
  return (
    <section className="virtual-list-demo" aria-labelledby="virtual-list-title">
      <style>{styles}</style>
      <div className="query-eyebrow">Try it 2 · Split and measure</div>
      <h2 id="virtual-list-title">10,000 rows, only a viewport rendered</h2>
      <p>
        Scroll the fixed-height list. Windowing keeps DOM rows limited to the
        visible area plus a small overscan. Record this component in React
        DevTools Profiler; render durations are also logged in the console.
      </p>
      <Profiler id="10,000-row virtual list" onRender={logProfilerRender}>
        <VirtualizedRows />
      </Profiler>
    </section>
  )
}

export default VirtualizedListDemo
