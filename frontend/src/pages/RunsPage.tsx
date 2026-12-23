import { useDeferredValue, useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import type { PaginatedRuns, RunStatus, RunSummary } from '../api/types'
import RunTable from '../components/RunTable'
import { formatInteger } from '../utils/format'

const statusOptions: Array<{ value: '' | RunStatus; label: string }> = [
  { value: '', label: 'All statuses' },
  { value: 'draft', label: 'Draft' },
  { value: 'processing', label: 'Processing' },
  { value: 'completed', label: 'Completed' },
  { value: 'partial_submission', label: 'Partial submission' },
  { value: 'failed', label: 'Failed' },
  { value: 'correction_pending', label: 'Correction pending' },
]
const EMPTY_RUNS: RunSummary[] = []

interface RunsPageProps {
  data: PaginatedRuns | null
  error: string
  loading: boolean
  offset: number
  pageSize: number
  search: string
  status: string
  onRefresh: () => void
  onSearch: (value: string) => void
  onStatus: (value: string) => void
  onNextPage: () => void
  onPreviousPage: () => void
  onSelectRun: (run: RunSummary) => void
}

export default function RunsPage({
  data,
  error,
  loading,
  offset,
  pageSize,
  search,
  status,
  onRefresh,
  onSearch,
  onStatus,
  onNextPage,
  onPreviousPage,
  onSelectRun,
}: RunsPageProps) {
  const [query, setQuery] = useState(search)
  const deferredQuery = useDeferredValue(query)
  const runs = data?.items ?? EMPTY_RUNS
  const total = data?.total || 0
  const rangeStart = total === 0 ? 0 : offset + 1
  const rangeEnd = Math.min(offset + pageSize, total)
  const hasNextPage = offset + pageSize < total

  useEffect(() => setQuery(search), [search])
  useEffect(() => onSearch(deferredQuery), [deferredQuery, onSearch])

  return (
    <main className="page-content">
      <div className="page-heading page-heading--compact">
        <div>
          <p className="eyebrow">HISTORY</p>
          <h1>Payroll runs</h1>
          <p>Search and filter the full run history across all result pages.</p>
        </div>
        <button className="button button--secondary" onClick={onRefresh} type="button">Refresh</button>
      </div>

      {error && <div className="inline-error" role="alert">{error}<button className="text-link" onClick={onRefresh} type="button">Retry</button></div>}

      <section className="card runs-page-card">
        <div className="runs-toolbar">
          <div className="runs-toolbar__title"><h2>All runs</h2><span className="count-pill">{formatInteger(total)}</span></div>
          <div className="runs-toolbar__filters">
            <label className="search-field">
              <Search size={16} aria-hidden="true" />
              <span className="sr-only">Search all payroll runs</span>
              <input onChange={(event) => setQuery(event.target.value)} placeholder="Search all payroll runs" type="search" value={query} />
            </label>
            <label className="select-field">
              <span className="sr-only">Filter by status</span>
              <select onChange={(event) => onStatus(event.target.value)} value={status}>
                {statusOptions.map((option) => <option value={option.value} key={option.value}>{option.label}</option>)}
              </select>
            </label>
          </div>
        </div>
        <p className="filter-note">Search matches run IDs, filenames, statuses, and employee identifiers/names across the full dataset.</p>
        {error && !data ? (
          <div className="empty-state"><strong>Run history is unavailable</strong><p>Check your API connection and try again.</p></div>
        ) : (
          <RunTable
            runs={runs}
            onSelect={onSelectRun}
            loading={loading}
            emptyTitle={query || status ? 'No matching runs' : 'No payroll runs yet'}
            emptyMessage={query || status ? 'Try another search or status filter.' : 'Upload a payroll CSV to create a draft.'}
          />
        )}
        <div className="pagination">
          <span>Showing {formatInteger(rangeStart)}–{formatInteger(rangeEnd)} of {formatInteger(total)}</span>
          <div>
            <button className="button button--secondary button--small" disabled={offset === 0 || loading} onClick={onPreviousPage} type="button">Previous</button>
            <button className="button button--secondary button--small" disabled={!hasNextPage || loading} onClick={onNextPage} type="button">Next</button>
          </div>
        </div>
      </section>
    </main>
  )
}
