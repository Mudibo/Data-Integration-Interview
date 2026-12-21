import { useMemo, useState } from 'react'
import { Search } from 'lucide-react'
import RunTable from '../components/RunTable'
import { formatInteger } from '../utils/format'

const statusOptions = [
  { value: 'all', label: 'All statuses' },
  { value: 'processing', label: 'Processing' },
  { value: 'completed', label: 'Completed' },
  { value: 'partial_submission', label: 'Partial submission' },
  { value: 'failed', label: 'Failed' },
]
const EMPTY_RUNS = []

export default function RunsPage({
  data,
  error,
  loading,
  offset,
  pageSize,
  onRefresh,
  onNextPage,
  onPreviousPage,
  onSelectRun,
}) {
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const runs = data?.items ?? EMPTY_RUNS

  const filteredRuns = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()

    return runs.filter((run) => {
      const matchesQuery =
        !normalizedQuery || run.filename.toLowerCase().includes(normalizedQuery)
      const matchesStatus = statusFilter === 'all' || run.status === statusFilter
      return matchesQuery && matchesStatus
    })
  }, [query, runs, statusFilter])

  const total = data?.total || 0
  const rangeStart = total === 0 ? 0 : offset + 1
  const rangeEnd = Math.min(offset + pageSize, total)
  const hasNextPage = offset + pageSize < total

  return (
    <main className="page-content">
      <div className="page-heading page-heading--compact">
        <div>
          <p className="eyebrow">HISTORY</p>
          <h1>Payroll runs</h1>
          <p>Review file processing, exceptions, and submission status.</p>
        </div>
        <button className="button button--secondary" onClick={onRefresh}>
          Refresh
        </button>
      </div>

      {error && (
        <div className="inline-error" role="alert">
          {error}
          <button className="text-link" onClick={onRefresh}>
            Retry
          </button>
        </div>
      )}

      <section className="card runs-page-card">
        <div className="runs-toolbar">
          <div className="runs-toolbar__title">
            <h2>All runs</h2>
            <span className="count-pill">{formatInteger(total)}</span>
          </div>
          <div className="runs-toolbar__filters">
            <label className="search-field">
              <Search size={16} aria-hidden="true" />
              <span className="sr-only">Search filenames on this page</span>
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search this page"
              />
            </label>
            <label className="select-field">
              <span className="sr-only">Filter by status</span>
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
              >
                {statusOptions.map((option) => (
                  <option value={option.value} key={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        <p className="filter-note">
          Search and status filters apply to the current page of recent runs.
        </p>

        {error && !data ? (
          <div className="empty-state">
            <strong>Run history is unavailable</strong>
            <p>Check your API connection and try again.</p>
          </div>
        ) : (
          <RunTable
            runs={filteredRuns}
            onSelect={onSelectRun}
            loading={loading && !data}
            emptyTitle={query || statusFilter !== 'all' ? 'No matching runs' : 'No payroll runs yet'}
            emptyMessage={
              query || statusFilter !== 'all'
                ? 'Try another filename or status filter.'
                : 'Upload a payroll CSV to start your run history.'
            }
          />
        )}

        <div className="pagination">
          <span>
            Showing {formatInteger(rangeStart)}–{formatInteger(rangeEnd)} of{' '}
            {formatInteger(total)}
          </span>
          <div>
            <button
              className="button button--secondary button--small"
              type="button"
              onClick={onPreviousPage}
              disabled={offset === 0 || loading}
            >
              Previous
            </button>
            <button
              className="button button--secondary button--small"
              type="button"
              onClick={onNextPage}
              disabled={!hasNextPage || loading}
            >
              Next
            </button>
          </div>
        </div>
      </section>
    </main>
  )
}
