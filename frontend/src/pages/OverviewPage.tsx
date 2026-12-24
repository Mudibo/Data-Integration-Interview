import {
  AlertTriangle,
} from 'lucide-react'
import type { PaginatedRuns, RunSummary } from '../api/types'
import MetricCard from '../components/MetricCard'
import RunTable from '../components/RunTable'
import VolumeChart from '../components/VolumeChart'
import { useCountUp } from '../hooks/useCountUp'
import { formatInteger } from '../utils/format'

function getNeedsAttention(run: RunSummary) {
  return (
    run.status === 'failed' ||
    run.status === 'partial_submission' ||
    run.rows_rejected > 0 ||
    run.conflicts > 0
  )
}

function getCompletionPercent(runs: RunSummary[]) {
  if (runs.length === 0) return 0
  const completed = runs.filter((run) => run.status === 'completed').length
  return Math.round((completed / runs.length) * 100)
}

export default function OverviewPage({
  data,
  error,
  loading,
  onRefresh,
  onSelectRun,
  onViewRuns,
}: {
  data: PaginatedRuns | null
  error: string
  loading: boolean
  onRefresh: () => void
  onSelectRun: (run: RunSummary) => void
  onViewRuns: () => void
}) {
  const runs = data?.items || []
  const loadedRecords = runs.reduce((total, run) => total + run.rows_loaded, 0)
  const attentionCount = runs.filter(getNeedsAttention).length
  const recentRunsLabel = `Latest ${runs.length} ${
    runs.length === 1 ? 'run' : 'runs'
  }`
  // Count-up hooks must run before the early returns below.
  const shownTotalRuns = useCountUp(data?.total || 0)
  const shownRecords = useCountUp(loadedRecords)
  const shownCompletion = useCountUp(getCompletionPercent(runs))

  if (loading && !data) {
    return (
      <main className="page-content">
        <div className="page-loading" role="status">
          <span className="spinner" />
          Loading your payroll workspace…
        </div>
      </main>
    )
  }

  if (error && !data) {
    return (
      <main className="page-content">
        <div className="page-heading">
          <div>
            <h1>Payroll operations</h1>
            <p>Monitor payroll imports, data quality, and submissions.</p>
          </div>
        </div>
        <div className="error-panel" role="alert">
          <AlertTriangle size={20} />
          <div>
            <strong>Couldn’t load the dashboard</strong>
            <p>{error}</p>
          </div>
          <button className="button button--secondary" onClick={onRefresh}>
            Try again
          </button>
        </div>
      </main>
    )
  }

  return (
    <main className="page-content">
      {error && (
        <div className="inline-error" role="alert">
          {error}
          <button className="text-link" onClick={onRefresh}>
            Retry
          </button>
        </div>
      )}

      <div className="page-heading">
        <div>
          <p className="eyebrow">PAYROLL WORKSPACE</p>
          <h1>Hello, Admin</h1>
          <p>Here’s what’s happening across your payroll submissions.</p>
        </div>
      </div>

      {attentionCount > 0 && (
        <section
          className="attention-summary"
          aria-label="Payroll runs needing attention"
        >
          <div className="attention-summary__copy">
            <span className="attention-summary__icon" aria-hidden="true">
              <AlertTriangle size={20} />
            </span>
            <div>
              <h2>
                {attentionCount}{' '}
                {attentionCount === 1
                  ? 'recent run needs'
                  : 'recent runs need'}{' '}
                attention
              </h2>
              <p>
                Review rejected rows or incomplete submissions.
              </p>
            </div>
          </div>
          <button
            className="button button--secondary attention-summary__action"
            type="button"
            onClick={onViewRuns}
          >
            Review runs
          </button>
        </section>
      )}

      <section className="overview-summary" aria-label="Payroll summary">
        <div className="overview-section-heading">
          <h2>At a glance</h2>
          <p>{recentRunsLabel}</p>
        </div>
        <div className="overview-metrics">
          <MetricCard
            compact
            label="Total runs"
            value={formatInteger(shownTotalRuns)}
            helper="All history"
          />
          <MetricCard
            compact
            label="Records loaded"
            value={formatInteger(shownRecords)}
          />
          <MetricCard
            compact
            label="Completion"
            value={runs.length > 0 ? `${shownCompletion}%` : '—'}
          />
        </div>
      </section>

      <section className="card recent-runs-card">
        <div className="card-heading">
          <div>
            <h2>Recent payroll runs</h2>
          </div>
          <button className="text-link" onClick={onViewRuns}>
            View all <span aria-hidden="true">→</span>
          </button>
        </div>
        <RunTable
          runs={runs.slice(0, 5)}
          onSelect={onSelectRun}
          loading={loading}
        />
      </section>

      <details className="activity-disclosure">
        <summary>View processing volume</summary>
        <div className="activity-disclosure__content">
          <VolumeChart runs={runs} onSelectRun={onSelectRun} />
        </div>
      </details>
    </main>
  )
}
