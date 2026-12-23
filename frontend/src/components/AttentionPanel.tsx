import { AlertCircle, ArrowRight, CheckCircle2 } from 'lucide-react'
import type { RunSummary } from '../api/types'
import StatusBadge from './StatusBadge'
import { formatInteger } from '../utils/format'

function needsAttention(run: RunSummary) {
  return (
    run.status === 'failed' ||
    run.status === 'partial_submission' ||
    run.rows_rejected > 0 ||
    run.conflicts > 0
  )
}

export default function AttentionPanel({
  runs,
  onSelectRun,
  onViewAll,
}: {
  runs: RunSummary[]
  onSelectRun: (run: RunSummary) => void
  onViewAll: () => void
}) {
  const flaggedRuns = runs.filter(needsAttention).slice(0, 3)

  return (
    <section className="card attention-card">
      <div className="card-heading">
        <div>
          <div className="heading-with-count">
            <h2>Needs attention</h2>
            <span className="count-pill">{formatInteger(flaggedRuns.length)}</span>
          </div>
          <p>Recent runs that may need a review</p>
        </div>
        <span className="heading-icon heading-icon--amber">
          <AlertCircle size={17} />
        </span>
      </div>

      {flaggedRuns.length === 0 ? (
        <div className="attention-empty">
          <CheckCircle2 size={20} />
          <span>All recent runs are looking good.</span>
        </div>
      ) : (
        <ul className="attention-list">
          {flaggedRuns.map((run) => {
            const exceptionCount = run.rows_rejected + run.conflicts

            return (
              <li key={run.id}>
                <button
                  className="attention-item"
                  type="button"
                  onClick={() => onSelectRun(run)}
                >
                  <span className="attention-item__icon">
                    <AlertCircle size={17} />
                  </span>
                  <span className="attention-item__copy">
                    <strong>{run.filename}</strong>
                    <small>
                      {exceptionCount > 0
                        ? `${formatInteger(exceptionCount)} rejected or conflicting rows`
                        : 'Submission needs attention'}
                    </small>
                    <StatusBadge status={run.status} />
                  </span>
                  <ArrowRight size={16} aria-hidden="true" />
                </button>
              </li>
            )
          })}
        </ul>
      )}

      <button className="text-link attention-card__all" onClick={onViewAll}>
        View payroll runs <ArrowRight size={15} />
      </button>
    </section>
  )
}
