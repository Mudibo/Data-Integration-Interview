import { Activity } from 'lucide-react'
import type { RunSummary } from '../api/types'
import { formatInteger } from '../utils/format'

export default function VolumeChart({
  runs,
  onSelectRun,
}: {
  runs: RunSummary[]
  onSelectRun: (run: RunSummary) => void
}) {
  const chartRuns = [...runs].slice(0, 7).reverse()
  const maxRows = Math.max(1, ...chartRuns.map((run) => run.rows_loaded))

  return (
    <section className="card volume-card">
      <div className="card-heading">
        <div>
          <h2>Recent processing volume</h2>
          <p>Loaded records in the latest runs</p>
        </div>
        <span className="heading-icon heading-icon--blue">
          <Activity size={17} />
        </span>
      </div>

      {chartRuns.length === 0 ? (
        <div className="chart-empty">Run data will appear here after an upload.</div>
      ) : (
        <div className="volume-chart" aria-label="Loaded payroll records by run">
          {chartRuns.map((run) => {
            const height = Math.max(12, (run.rows_loaded / maxRows) * 112)

            return (
              <button
                className="volume-chart__bar"
                key={run.id}
                type="button"
                onClick={() => onSelectRun(run)}
                aria-label={`${run.filename}: ${formatInteger(run.rows_loaded)} records loaded`}
                title={`${run.filename}: ${formatInteger(run.rows_loaded)} loaded`}
              >
                <span className="volume-chart__value">
                  {formatInteger(run.rows_loaded)}
                </span>
                <span
                  className="volume-chart__column"
                  style={{ height: `${height}px` }}
                />
                <span className="volume-chart__label">
                  {new Intl.DateTimeFormat('en-KE', {
                    day: 'numeric',
                    month: 'short',
                  }).format(new Date(run.created_at))}
                </span>
              </button>
            )
          })}
        </div>
      )}
    </section>
  )
}
