import {
  Suspense,
  useDeferredValue,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import { ArrowLeft, Download, FileText, Search, ShieldCheck } from 'lucide-react'
import {
  getDemoOverview,
  getDemoRun,
  getDemoSampleReport,
  listDemoRuns,
} from '../api/demo'
import type {
  DemoOverview,
  DemoRunDetail,
  DemoRunStatus,
  DemoRunSummary,
} from '../api/types'
import { downloadDemoReport } from '../utils/demoPdf'
import { formatDate, formatInteger } from '../utils/format'
import { navigate } from '../routing/navigation'

const PAGE_SIZE = 20
const STATUS_LABELS: Record<DemoRunStatus | 'all', string> = {
  all: 'All statuses',
  completed: 'Completed',
  partial_submission: 'Partial submission',
  failed: 'Failed',
}

function DemoSectionBoundary({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div className="demo-skeleton" role="status">Loading demo section…</div>}>{children}</Suspense>
}

export default function DemoPage() {
  const [overview, setOverview] = useState<DemoOverview | null>(null)
  const [runs, setRuns] = useState<DemoRunSummary[]>([])
  const [selectedRun, setSelectedRun] = useState<DemoRunDetail | null>(null)
  const [report, setReport] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<DemoRunStatus | ''>('')
  const [offset, setOffset] = useState(0)
  const [total, setTotal] = useState(0)
  const [overviewError, setOverviewError] = useState('')
  const [runsError, setRunsError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [loadingOverview, setLoadingOverview] = useState(true)
  const [loadingRuns, setLoadingRuns] = useState(true)
  const [loadingReport, setLoadingReport] = useState(false)
  const [reportError, setReportError] = useState('')
  const [reloadVersion, setReloadVersion] = useState(0)
  const deferredSearch = useDeferredValue(search)

  useEffect(() => {
    let active = true
    getDemoOverview()
      .then((result) => {
        if (active) setOverview(result)
      })
      .catch((error: unknown) => {
        if (active) setOverviewError(error instanceof Error ? error.message : 'Could not load demo metrics.')
      })
      .finally(() => {
        if (active) setLoadingOverview(false)
      })
    return () => {
      active = false
    }
  }, [reloadVersion])

  useEffect(() => {
    let active = true
    listDemoRuns({
      limit: PAGE_SIZE,
      offset,
      search: deferredSearch,
      status,
    })
      .then((page) => {
        if (!active) return
        setRuns(page.items)
        setTotal(page.total)
      })
      .catch((error: unknown) => {
        if (active) setRunsError(error instanceof Error ? error.message : 'Could not load demo runs.')
      })
      .finally(() => {
        if (active) setLoadingRuns(false)
      })
    return () => {
      active = false
    }
  }, [deferredSearch, offset, reloadVersion, status])

  async function selectRun(run: DemoRunSummary) {
    setSelectedRun(null)
    setDetailError('')
    try {
      setSelectedRun(await getDemoRun(run.id))
    } catch (error) {
      setDetailError(error instanceof Error ? error.message : 'Could not load the demo run.')
    }
  }

  async function loadSampleReport() {
    setLoadingReport(true)
    setReportError('')
    try {
      const nextReport = await getDemoSampleReport()
      setReport(nextReport)
    } catch (error) {
      setReportError(error instanceof Error ? error.message : 'Could not load the sample report.')
    } finally {
      setLoadingReport(false)
    }
  }

  function reloadDemo() {
    setLoadingOverview(true)
    setLoadingRuns(true)
    setOverviewError('')
    setRunsError('')
    setReloadVersion((value) => value + 1)
  }

  return (
    <main className="demo-page">
      <header className="demo-header">
        <button className="text-link" onClick={() => navigate('/')} type="button"><ArrowLeft size={16} /> Back</button>
        <div className="demo-header__brand"><span className="brand-mark" aria-hidden="true">e</span><strong>ETAXFILER</strong></div>
        <button className="button button--secondary" onClick={() => navigate('/login')} type="button">Admin sign in</button>
      </header>
      <div className="demo-banner" role="note">
        <ShieldCheck size={18} aria-hidden="true" />
        <strong>Demo data — read only</strong>
        <span>All run records, validation examples, and gateway receipts are synthetic.</span>
      </div>

      <div className="demo-content">
        <section className="demo-intro">
          <p className="eyebrow">PUBLIC EXPLORATION</p>
          <h1>Payroll operations at a glance</h1>
          <p>Explore searchable sample runs and a sanitized processing report. No employee-level data is shown.</p>
        </section>

        <DemoSectionBoundary>
          <section className="demo-overview-section" aria-labelledby="demo-overview-title">
            <div className="demo-section-heading"><div><h2 id="demo-overview-title">Synthetic activity</h2><p>Metrics are aggregated from the isolated demo dataset.</p></div></div>
            {loadingOverview && <div className="demo-skeleton" role="status">Loading summary…</div>}
            {overviewError && <div className="error-panel" role="alert"><div><strong>Demo metrics are unavailable</strong><p>{overviewError}</p></div><button className="button button--secondary" onClick={reloadDemo} type="button">Try again</button></div>}
            {overview && (
              <div className="demo-metrics">
                <Metric label="Synthetic runs" value={overview.total_runs} />
                <Metric label="Completed" value={overview.completed_runs} />
                <Metric label="Rows processed" value={overview.rows_loaded} />
                <Metric label="Rows requiring review" value={overview.rows_rejected} />
              </div>
            )}
          </section>
        </DemoSectionBoundary>

        <section className="demo-history card">
          <div className="demo-section-heading">
            <div><h2>Sample run history</h2><p>Search and filter across the full synthetic dataset.</p></div>
            <span className="count-pill">{formatInteger(total)} runs</span>
          </div>
          <div className="demo-filters">
            <label className="search-field">
              <Search size={16} aria-hidden="true" />
              <span className="sr-only">Search demo run history</span>
              <input onChange={(event) => { setSearch(event.target.value); setOffset(0); setLoadingRuns(true); setRunsError('') }} placeholder="Search synthetic files or run IDs" type="search" value={search} />
            </label>
            <label className="select-field"><span className="sr-only">Filter demo runs by status</span><select onChange={(event) => { setStatus(event.target.value as DemoRunStatus | ''); setOffset(0); setLoadingRuns(true); setRunsError('') }} value={status}>
              {Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value === 'all' ? '' : value}>{label}</option>)}
            </select></label>
          </div>
          {deferredSearch !== search && <span className="sr-only" role="status">Updating search results</span>}
          {runsError && <div className="inline-error" role="alert">{runsError}<button className="text-link" onClick={reloadDemo} type="button">Retry</button></div>}
          {loadingRuns ? <div className="demo-skeleton" role="status">Loading synthetic run history…</div> : runs.length === 0 ? <div className="empty-state"><strong>No demo runs match those filters.</strong><p>Try another search or status.</p></div> : (
            <div className="table-scroll"><table className="run-table">
              <thead><tr><th>FILE</th><th>ROWS LOADED</th><th>STATUS</th><th>CREATED</th><th><span className="sr-only">Details</span></th></tr></thead>
              <tbody>{runs.map((run) => <tr key={run.id}>
                <td><button className="run-table__file-link" onClick={() => void selectRun(run)} type="button"><span className="run-table__filename">{run.filename}</span></button></td>
                <td>{formatInteger(run.rows_loaded)} / {formatInteger(run.rows_read)}</td>
                <td><span className={`status-badge status-badge--${run.status}`}>{STATUS_LABELS[run.status]}</span></td>
                <td>{formatDate(run.created_at)}</td>
                <td><button className="button button--secondary button--small" onClick={() => void selectRun(run)} type="button">View</button></td>
              </tr>)}</tbody>
            </table></div>
          )}
          <div className="pagination">
            <span>Showing {total === 0 ? 0 : offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {formatInteger(total)}</span>
            <div>
              <button className="button button--secondary button--small" disabled={offset === 0 || loadingRuns} onClick={() => { setLoadingRuns(true); setRunsError(''); setOffset((value) => Math.max(0, value - PAGE_SIZE)) }} type="button">Previous</button>
              <button className="button button--secondary button--small" disabled={offset + PAGE_SIZE >= total || loadingRuns} onClick={() => { setLoadingRuns(true); setRunsError(''); setOffset((value) => value + PAGE_SIZE) }} type="button">Next</button>
            </div>
          </div>
        </section>

        {detailError && <div className="inline-error" role="alert">{detailError}</div>}
        {selectedRun && (
          <section className="card demo-detail" aria-labelledby="demo-detail-title">
            <div className="demo-section-heading"><div><p className="eyebrow">SANITIZED SAMPLE</p><h2 id="demo-detail-title">{selectedRun.filename}</h2><p>Run ID: <code>{selectedRun.id}</code></p></div><button className="button button--secondary" onClick={() => setSelectedRun(null)} type="button">Close</button></div>
            <div className="demo-detail__metrics">
              <Metric label="Rows read" value={selectedRun.rows_read} />
              <Metric label="Rows loaded" value={selectedRun.rows_loaded} />
              <Metric label="Rows rejected" value={selectedRun.rows_rejected} />
              <Metric label="Conflicts" value={selectedRun.conflicts} />
            </div>
            <div className="demo-detail__columns">
              <div><h3>Validation examples</h3>{selectedRun.validation_examples.length ? <ul>{selectedRun.validation_examples.map((example) => <li key={example}>{example}</li>)}</ul> : <p>No validation examples for this run.</p>}</div>
              <div><h3>Mock gateway receipts</h3>{selectedRun.gateway_receipts.length ? <ul>{selectedRun.gateway_receipts.map((receipt) => <li key={receipt.batch_index}>Batch {receipt.batch_index + 1}: {receipt.status} · {receipt.accepted_count} accepted · {receipt.rejected_count} rejected · {receipt.receipt || 'No receipt'}</li>)}</ul> : <p>No mock gateway receipts are available.</p>}</div>
            </div>
            <button className="button button--primary" onClick={() => downloadDemoReport(selectedRun)} type="button"><Download size={16} /> Download synthetic report PDF</button>
          </section>
        )}

        <section className="card demo-report">
          <div className="demo-section-heading"><div><h2>Sample report</h2><p>Preview a backend-generated report with only sanitized synthetic data.</p></div><FileText size={21} aria-hidden="true" /></div>
          <button className="button button--secondary" disabled={loadingReport} onClick={() => void loadSampleReport()} type="button">{loadingReport ? 'Loading report…' : 'Preview sample report'}</button>
          {reportError && <div className="inline-error" role="alert">{reportError}</div>}
          {report && <pre className="demo-report__preview">{report}</pre>}
        </section>
        <p className="demo-footer">This public view is read-only. Admin-only payroll actions require administrator sign in.</p>
      </div>
    </main>
  )
}

function Metric({ label, value }: { label: string; value: number }) {
  return <article className="demo-metric"><span>{label}</span><strong>{formatInteger(value)}</strong></article>
}
