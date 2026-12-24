import { useDeferredValue, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import {
  ArrowLeft,
  ChevronRight,
  CircleCheck,
  Database,
  Download,
  FileText,
  Files,
  LayoutDashboard,
  Lock,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  ShieldCheck,
  TriangleAlert,
  type LucideIcon,
} from 'lucide-react'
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
import { useCountUp } from '../hooks/useCountUp'
import { navigate } from '../routing/navigation'
import { downloadDemoReport } from '../utils/demoPdf'
import { formatInteger } from '../utils/format'
import '../demo.css'

const PAGE_SIZE = 20
const STATUS_LABELS: Record<DemoRunStatus | 'all', string> = {
  all: 'All statuses',
  completed: 'Completed',
  partial_submission: 'Partial submission',
  failed: 'Failed',
}
const SECTIONS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'runs', label: 'Sample runs', icon: Files },
  { id: 'attention', label: 'Needs attention', icon: TriangleAlert },
  { id: 'report', label: 'Sample report', icon: FileText },
] as const
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']

type SectionId = (typeof SECTIONS)[number]['id']

function greetingFor(date: Date): string {
  const hour = date.getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
}

/** Compact timestamp for the run table, e.g. "24 Dec, 13:42". Keeps the table within its card at laptop widths. */
function formatRunDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(date)
}

function pluralize(count: number, singular: string, plural = `${singular}s`): string {
  return `${formatInteger(count)} ${count === 1 ? singular : plural}`
}

function percentOf(part: number, whole: number): number {
  if (!whole || !Number.isFinite(part) || !Number.isFinite(whole)) return 0
  return Math.min(100, Math.max(0, Math.round((part / whole) * 100)))
}

/** Short tag for the file tile, e.g. "demo_november_payroll.csv" → "NOV". */
function fileTag(filename: string): string {
  const token = filename
    .toLowerCase()
    .split(/[_.\-\s]/)
    .find((part) => MONTHS.includes(part.slice(0, 3)))
  return token ? token.slice(0, 3).toUpperCase() : 'CSV'
}

function AnimatedNumber({ value, suffix = '' }: { value: number; suffix?: string }) {
  const shown = useCountUp(value)
  return (
    <>
      {formatInteger(shown)}
      {suffix}
    </>
  )
}

export default function DemoPage() {
  const [overview, setOverview] = useState<DemoOverview | null>(null)
  const [runs, setRuns] = useState<DemoRunSummary[]>([])
  const [selectedRun, setSelectedRun] = useState<DemoRunDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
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
  const [refreshedAt, setRefreshedAt] = useState<Date | null>(null)
  const [greeting] = useState(() => greetingFor(new Date()))
  const [today] = useState(() => new Date())
  const [activeSection, setActiveSection] = useState<SectionId>('overview')
  const deferredSearch = useDeferredValue(search)
  const detailRequest = useRef(0)
  const autoSelected = useRef(false)
  const lockRef = useRef<number | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(true)

  useEffect(() => {
    let active = true
    getDemoOverview()
      .then((result) => {
        if (!active) return
        setOverview(result)
        setRefreshedAt(new Date())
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

  // Scroll spy: the active link is whichever section is at or just above the
  // top third of the viewport. Recomputed on every scroll, so it always
  // follows the user. While a link-triggered smooth scroll is running it is
  // held on the clicked section instead.
  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      if (lockRef.current !== null) return
      setActiveSection(currentSection())
    }
    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(update)
    }
    update()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      window.cancelAnimationFrame(frame)
      if (lockRef.current !== null) window.clearTimeout(lockRef.current)
    }
  }, [])

  function jumpToSection(id: SectionId) {
    setActiveSection(id)
    if (lockRef.current !== null) window.clearTimeout(lockRef.current)
    lockRef.current = window.setTimeout(() => {
      lockRef.current = null
      setActiveSection(currentSection())
    }, 1200)
    window.history.replaceState(null, '', `#${id}`)
    scrollToSection(id)
  }

  async function selectRun(run: DemoRunSummary) {
    const requestId = ++detailRequest.current
    setSelectedRun(null)
    setDetailError('')
    setDetailLoading(true)
    try {
      const detail = await getDemoRun(run.id)
      if (requestId === detailRequest.current) setSelectedRun(detail)
    } catch (error) {
      if (requestId === detailRequest.current) {
        setDetailError(error instanceof Error ? error.message : 'Could not load the demo run.')
      }
    } finally {
      if (requestId === detailRequest.current) setDetailLoading(false)
    }
  }

  // Show the first run's sanitized details on arrival so the dashboard is never empty.
  useEffect(() => {
    if (autoSelected.current || loadingRuns || runs.length === 0) return
    autoSelected.current = true
    void selectRun(runs[0])
  }, [runs, loadingRuns])

  async function loadSampleReport() {
    setLoadingReport(true)
    setReportError('')
    try {
      setReport(await getDemoSampleReport())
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

  function changeSearch(value: string) {
    setSearch(value)
    setOffset(0)
    setLoadingRuns(true)
    setRunsError('')
  }

  function changeStatus(value: DemoRunStatus | '') {
    setStatus(value)
    setOffset(0)
    setLoadingRuns(true)
    setRunsError('')
  }

  function changePage(direction: -1 | 1) {
    setLoadingRuns(true)
    setRunsError('')
    setOffset((value) => Math.max(0, value + direction * PAGE_SIZE))
  }

  function showStatus(value: DemoRunStatus) {
    changeStatus(value)
    scrollToSection('runs')
  }

  function downloadSelectedReport() {
    if (selectedRun) downloadDemoReport(selectedRun)
  }

  const attentionCount = overview ? overview.partial_submission_runs + overview.failed_runs : 0
  const completionRate = overview ? percentOf(overview.completed_runs, overview.total_runs) : 0
  const acceptanceRate = overview ? percentOf(overview.rows_loaded, overview.rows_read) : 0
  const pageStart = total === 0 ? 0 : offset + 1
  const pageEnd = Math.min(offset + PAGE_SIZE, total)
  const todayLabel = useMemo(
    () => new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(today),
    [today],
  )

  return (
    <main className={sidebarOpen ? 'dash' : 'dash dash--collapsed'}>
      <aside id="demo-sidebar" className="dash-sidebar" aria-label="Demo navigation">
        <div className="dash-brand">
          <span className="brand-mark" aria-hidden="true">e</span>
          <span className="dash-collapsible">
            <strong>ETAXFILER</strong>
            <small>PAYROLL OPERATIONS</small>
          </span>
          <button
            aria-controls="demo-sidebar"
            aria-expanded={sidebarOpen}
            aria-label={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
            className="dash-sidebar-toggle"
            onClick={() => setSidebarOpen((open) => !open)}
            title={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
            type="button"
          >
            {sidebarOpen ? <PanelLeftClose size={18} aria-hidden="true" /> : <PanelLeftOpen size={18} aria-hidden="true" />}
          </button>
        </div>
        <p className="dash-sidebar__label dash-collapsible">Workspace</p>
        <nav className="dash-nav" aria-label="Dashboard sections">
          {SECTIONS.map(({ id, label, icon: Icon }) => (
            <a
              key={id}
              href={`#${id}`}
              className="dash-nav__link"
              aria-current={activeSection === id ? 'true' : undefined}
              onClick={(event) => {
                event.preventDefault()
                jumpToSection(id)
              }}
            >
              <span className="dash-nav__icon" aria-hidden="true"><Icon size={16} /></span>
              <span className="dash-collapsible">{label}</span>
            </a>
          ))}
        </nav>
        <div className="dash-sidebar__bottom">
          <button className="dash-nav__link dash-nav__button" onClick={() => navigate('/')} type="button">
            <span className="dash-nav__icon" aria-hidden="true"><ArrowLeft size={16} /></span>
            <span className="dash-collapsible">Back to home</span>
          </button>
          <div className="dash-gateway">
            <div className="dash-gateway__row">
              <span className="dash-gateway__dot" aria-hidden="true" />
              <span className="dash-collapsible">Demo gateway</span>
            </div>
            <div className="dash-collapsible">
              <small>Synthetic data · read only</small>
              <span className="dash-gateway__meta">
                {refreshedAt
                  ? `Last refreshed ${refreshedAt.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`
                  : 'Loading demo data…'}
              </span>
            </div>
          </div>
        </div>
      </aside>

      <div className="dash-main">
        <header className="dash-topbar">
          <div className="dash-topbar__left">
            <button className="dash-home" onClick={() => navigate('/')} type="button">
              <ArrowLeft size={16} aria-hidden="true" /> <span>Home</span>
            </button>
            <div className="dash-crumbs" aria-label="Breadcrumb">
              <span>Demo workspace</span>
              <span aria-hidden="true">/</span>
              <strong>Overview</strong>
            </div>
          </div>
          <div className="dash-topbar__right">
            <span className="dash-date">{todayLabel}</span>
            <span className="dash-mode"><ShieldCheck size={15} aria-hidden="true" /> DEMO · READ ONLY</span>
            <button className="dash-button dash-button--secondary dash-button--sm" onClick={() => navigate('/login')} type="button">
              <Lock size={15} aria-hidden="true" /> Admin sign in
            </button>
            <div className="dash-visitor" aria-label="Signed in as public visitor">
              <span className="dash-visitor__avatar" aria-hidden="true">V</span>
              <span>
                <strong>Visitor</strong>
                <small>Public explorer</small>
              </span>
            </div>
          </div>
        </header>

        <nav className="dash-chips" aria-label="Dashboard sections">
          {SECTIONS.map(({ id, label }) => (
            <a
              key={id}
              href={`#${id}`}
              aria-current={activeSection === id ? 'true' : undefined}
              onClick={(event) => {
                event.preventDefault()
                jumpToSection(id)
              }}
            >
              {label}
            </a>
          ))}
        </nav>

        <div className="dash-content">
          <section className="dash-hero" aria-labelledby="dash-title" id="overview">
            <div>
              <p className="dash-eyebrow">PUBLIC EXPLORATION</p>
              <h1 id="dash-title">{greeting}, explorer</h1>
              <p className="dash-hero__copy">
                Here is what is happening in the synthetic payroll dataset. Nothing on this page is a real employee record.
              </p>
            </div>
            <button
              className="dash-button dash-button--primary dash-hero__action"
              disabled={!selectedRun}
              onClick={downloadSelectedReport}
              title={selectedRun ? undefined : 'Select a run to download its report'}
              type="button"
            >
              <Download size={17} aria-hidden="true" /> Download sample report
            </button>
          </section>

          <div className="dash-banner" role="note">
            <ShieldCheck size={18} aria-hidden="true" />
            <div>
              <strong>Demo data — read only</strong>
              <span>All run records, validation examples, and gateway receipts are synthetic.</span>
            </div>
          </div>

          {attentionCount > 0 && (
            <section className="dash-alert" aria-label="Demo runs needing attention">
              <div className="dash-alert__copy">
                <span className="dash-alert__icon" aria-hidden="true"><TriangleAlert size={20} /></span>
                <div>
                  <h2>{pluralize(attentionCount, 'demo run')} need{attentionCount === 1 ? 's' : ''} attention</h2>
                  <p>Review rejected rows or incomplete submissions. Nothing is sent to a real gateway.</p>
                </div>
              </div>
              <button className="dash-button dash-button--secondary dash-button--sm" onClick={() => scrollToSection('runs')} type="button">
                Review runs
              </button>
            </section>
          )}

          <DemoSectionHead title="At a glance" note="All time · synthetic" />
          {loadingOverview && !overview && <div className="dash-skeleton dash-skeleton--kpi" role="status">Loading summary…</div>}
          {overviewError && (
            <div className="error-panel" role="alert">
              <div><strong>Demo metrics are unavailable</strong><p>{overviewError}</p></div>
              <button className="button button--secondary" onClick={reloadDemo} type="button">Try again</button>
            </div>
          )}
          {overview && (
            <div className="dash-kpis">
              <KpiCard icon={Files} tone="blue" label="Synthetic runs" value={overview.total_runs} helper="All time · synthetic" />
              <KpiCard icon={CircleCheck} tone="green" label="Completed" value={overview.completed_runs} helper={`${completionRate}% of sample runs`} />
              <KpiCard icon={Database} tone="blue" label="Rows processed" value={overview.rows_loaded} helper={`of ${formatInteger(overview.rows_read)} rows read`} />
              <KpiCard icon={TriangleAlert} tone="amber" label="Rows to review" value={overview.rows_rejected} helper="Exceptions or retry needed" />
            </div>
          )}

          <div className="dash-grid">
            <section id="runs" className="dash-card dash-card--runs" aria-labelledby="runs-title">
              <header className="dash-card__head">
                <div>
                  <h2 id="runs-title">Sample run history</h2>
                  <p>Search the full synthetic dataset. Select a run to see its details.</p>
                </div>
                <span className="dash-pill">{formatInteger(total)} runs</span>
              </header>

              <div className="dash-toolbar">
                <div className="dash-search">
                  <Search size={16} aria-hidden="true" />
                  <input
                    aria-label="Search demo run history"
                    onChange={(event) => changeSearch(event.target.value)}
                    placeholder="Search synthetic files or run IDs"
                    type="search"
                    value={search}
                  />
                </div>
                <select
                  aria-label="Filter demo runs by status"
                  className="dash-select"
                  onChange={(event) => changeStatus(event.target.value as DemoRunStatus | '')}
                  value={status}
                >
                  {Object.entries(STATUS_LABELS).map(([value, label]) => (
                    <option key={value} value={value === 'all' ? '' : value}>{label}</option>
                  ))}
                </select>
              </div>
              {deferredSearch !== search && <span className="sr-only" role="status">Updating search results</span>}
              {runsError && (
                <div className="inline-error" role="alert">
                  {runsError}
                  <button className="text-link" onClick={reloadDemo} type="button">Retry</button>
                </div>
              )}

              {loadingRuns ? (
                <div className="dash-skeleton" role="status">Loading synthetic run history…</div>
              ) : runs.length === 0 ? (
                <div className="dash-empty">
                  <strong>No demo runs match those filters.</strong>
                  <p>Try another search or status.</p>
                </div>
              ) : (
                <div className="dash-table-wrap">
                  <table className="dash-table">
                    <caption className="sr-only">Synthetic payroll runs</caption>
                    <thead>
                      <tr>
                        <th scope="col">File</th>
                        <th scope="col">Rows loaded</th>
                        <th scope="col">Status</th>
                        <th scope="col">Created</th>
                        <th scope="col"><span className="sr-only">Details</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      {runs.map((run) => {
                        const isSelected = selectedRun?.id === run.id
                        return (
                          <tr key={run.id} aria-current={isSelected ? 'true' : undefined} className={isSelected ? 'is-selected' : undefined}>
                            <td>
                              <div className="dash-file">
                                <span className="dash-file__tag" aria-hidden="true">{fileTag(run.filename)}</span>
                                <div>
                                  <strong>{run.filename}</strong>
                                  <small>{run.id}</small>
                                </div>
                              </div>
                            </td>
                            <td data-label="Rows loaded" className="dash-table__numeric">
                              {formatInteger(run.rows_loaded)} / {formatInteger(run.rows_read)}
                            </td>
                            <td>
                              <span className={`status-badge status-badge--${run.status}`}>{STATUS_LABELS[run.status]}</span>
                            </td>
                            <td data-label="Created">{formatRunDate(run.created_at)}</td>
                            <td className="dash-table__action">
                              <button className="dash-button dash-button--secondary dash-button--sm" onClick={() => void selectRun(run)} type="button">
                                View
                              </button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              <nav className="dash-pagination" aria-label="Run history pages">
                <span>Showing {pageStart}–{pageEnd} of {formatInteger(total)}</span>
                <div>
                  <button className="dash-button dash-button--secondary dash-button--sm" disabled={offset === 0 || loadingRuns} onClick={() => changePage(-1)} type="button">Previous</button>
                  <button className="dash-button dash-button--secondary dash-button--sm" disabled={offset + PAGE_SIZE >= total || loadingRuns} onClick={() => changePage(1)} type="button">Next</button>
                </div>
              </nav>
            </section>

            <div className="dash-side">
            <section id="attention" className="dash-card dash-card--attention" aria-labelledby="attention-title">
              <header className="dash-card__head">
                <div>
                  <h2 id="attention-title">Needs attention</h2>
                  <p>Items that need a quick look</p>
                </div>
                <span className="dash-pill">{formatInteger(attentionCount)}</span>
              </header>
              {!overview ? (
                <div className="dash-skeleton" role="status">Loading attention items…</div>
              ) : attentionCount === 0 ? (
                <p className="dash-empty">Nothing needs attention right now.</p>
              ) : (
                <ul className="dash-attention-list">
                  {overview.partial_submission_runs > 0 && (
                    <li className="dash-attention-item dash-attention-item--amber">
                      <span className="dash-attention-item__tile dash-attention-item__tile--amber" aria-hidden="true">!</span>
                      <div>
                        <h3>{pluralize(overview.partial_submission_runs, 'partial submission')}</h3>
                        <p>Some rows were rejected or left out of a mock gateway batch.</p>
                        <button className="dash-link" onClick={() => showStatus('partial_submission')} type="button">
                          Show partial runs <ChevronRight size={14} aria-hidden="true" />
                        </button>
                      </div>
                    </li>
                  )}
                  {overview.failed_runs > 0 && (
                    <li className="dash-attention-item dash-attention-item--red">
                      <span className="dash-attention-item__tile dash-attention-item__tile--red" aria-hidden="true">×</span>
                      <div>
                        <h3>{pluralize(overview.failed_runs, 'failed run')}</h3>
                        <p>Header or structure problems stopped these synthetic files.</p>
                        <button className="dash-link" onClick={() => showStatus('failed')} type="button">
                          Show failed runs <ChevronRight size={14} aria-hidden="true" />
                        </button>
                      </div>
                    </li>
                  )}
                </ul>
              )}
            </section>

            <section className="dash-card dash-card--health" aria-labelledby="health-title">
              <header className="dash-card__head">
                <div>
                  <h2 id="health-title">Run health</h2>
                  <p>Rows loaded across all demo runs</p>
                </div>
              </header>
              <div className="dash-health__figure">
                <strong><AnimatedNumber value={acceptanceRate} suffix="%" /></strong>
                <span>successfully loaded</span>
              </div>
              <div className="dash-meter" role="img" aria-label={`${acceptanceRate}% of rows loaded`}>
                <span className="dash-meter__fill" style={{ '--dash-meter-scale': acceptanceRate / 100 } as CSSProperties} />
              </div>
              <div className="dash-health__foot">
                <span className="dash-health__ok">{formatInteger(overview?.rows_loaded ?? 0)} loaded</span>
                <span className="dash-health__warn">{formatInteger(overview?.rows_rejected ?? 0)} need attention</span>
              </div>
            </section>

            </div>

            <section className="dash-card dash-card--volume" aria-labelledby="volume-title">
              <header className="dash-card__head">
                <div>
                  <h2 id="volume-title">Processing volume</h2>
                  <p>Rows loaded per day (synthetic)</p>
                </div>
                <span className="dash-pill">Last 7 days</span>
              </header>
              {!overview ? (
                <div className="dash-skeleton" role="status">Loading volume…</div>
              ) : (
                <VolumeChart volume={overview.processing_volume} />
              )}
            </section>

            <section id="detail" className="dash-card dash-card--detail" aria-labelledby="detail-title" aria-live="polite">
              {detailError && <div className="inline-error" role="alert">{detailError}</div>}
              {selectedRun ? (
                <>
                  <p className="dash-eyebrow">SANITIZED SAMPLE</p>
                  <header className="dash-card__head dash-card__head--detail">
                    <div>
                      <h2 id="detail-title">{selectedRun.filename}</h2>
                      <p>Run ID <code>{selectedRun.id}</code></p>
                    </div>
                    <span className={`status-badge status-badge--${selectedRun.status}`}>{STATUS_LABELS[selectedRun.status]}</span>
                  </header>
                  <div className="dash-stats">
                    <DetailStat label="Read" value={selectedRun.rows_read} />
                    <DetailStat label="Loaded" value={selectedRun.rows_loaded} />
                    <DetailStat label="Rejected" value={selectedRun.rows_rejected} warn={selectedRun.rows_rejected > 0} />
                    <DetailStat label="Conflicts" value={selectedRun.conflicts} warn={selectedRun.conflicts > 0} />
                  </div>
                  <h3 className="dash-subhead">Validation examples</h3>
                  {selectedRun.validation_examples.length ? (
                    <ul className="dash-list">
                      {selectedRun.validation_examples.map((example) => <li key={example}>{example}</li>)}
                    </ul>
                  ) : (
                    <p className="dash-muted">No validation examples for this run.</p>
                  )}
                  <h3 className="dash-subhead">Mock gateway receipts</h3>
                  {selectedRun.gateway_receipts.length ? (
                    <ul className="dash-list">
                      {selectedRun.gateway_receipts.map((receipt) => (
                        <li key={receipt.batch_index}>
                          Batch {receipt.batch_index + 1}: {receipt.status} · {receipt.accepted_count} accepted · {receipt.rejected_count} rejected · {receipt.receipt || 'No receipt'}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="dash-muted">No mock gateway receipts are available.</p>
                  )}
                  <footer className="dash-card__foot">
                    <small>Synthetic report · no employee data</small>
                    <button className="dash-button dash-button--primary dash-button--sm" onClick={() => downloadDemoReport(selectedRun)} type="button">
                      <Download size={15} aria-hidden="true" /> Download PDF
                    </button>
                  </footer>
                </>
              ) : detailLoading ? (
                <div className="dash-skeleton" role="status">Loading sanitized sample…</div>
              ) : (
                <div className="dash-empty">
                  <strong>Select a run to see its details.</strong>
                  <p>Sanitized validation examples and mock receipts appear here.</p>
                </div>
              )}
            </section>
          </div>

          <section id="report" className="dash-card dash-card--report" aria-labelledby="report-title">
            <header className="dash-card__head">
              <div>
                <h2 id="report-title">Sample report</h2>
                <p>Preview a backend-generated report with only sanitized synthetic data.</p>
              </div>
              <FileText size={21} aria-hidden="true" className="dash-card__icon" />
            </header>
            <button className="dash-button dash-button--secondary" disabled={loadingReport} onClick={() => void loadSampleReport()} type="button">
              {loadingReport ? 'Loading report…' : 'Preview sample report'}
            </button>
            {reportError && <div className="inline-error" role="alert">{reportError}</div>}
            {report && <pre className="dash-report">{report}</pre>}
          </section>

          <p className="dash-footer">This public view is read-only. Admin-only payroll actions require administrator sign in.</p>
        </div>
      </div>
    </main>
  )
}

/**
 * Returns the section that should be highlighted for the current scroll
 * position: the one whose top is closest above the top third of the viewport.
 * At the bottom of the page, the last section wins so it can be reached.
 */
function currentSection(): SectionId {
  const last = SECTIONS[SECTIONS.length - 1].id
  if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) return last

  const threshold = window.innerHeight * 0.35
  let best: SectionId = SECTIONS[0].id
  let bestTop = -Infinity
  for (const { id } of SECTIONS) {
    const node = document.getElementById(id)
    if (!node) continue
    const top = node.getBoundingClientRect().top
    // Strict comparison keeps the earlier section when two share a top edge.
    if (top <= threshold && top > bestTop) {
      best = id
      bestTop = top
    }
  }
  return best
}

function scrollToSection(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function DemoSectionHead({ title, note }: { title: string; note: string }) {
  return (
    <div className="dash-section-head">
      <h2>{title}</h2>
      <span>{note}</span>
    </div>
  )
}

function KpiCard({
  icon: Icon,
  label,
  value,
  helper,
  tone,
}: {
  icon: LucideIcon
  label: string
  value: number
  helper: string
  tone: 'blue' | 'green' | 'amber'
}) {
  return (
    <article className="dash-kpi">
      <span className={`dash-kpi__icon dash-kpi__icon--${tone}`} aria-hidden="true">
        <Icon size={20} strokeWidth={1.9} />
      </span>
      <div className="dash-kpi__body">
        <span className="dash-kpi__label">{label}</span>
        <strong className="dash-kpi__value"><AnimatedNumber value={value} /></strong>
        <span className="dash-kpi__helper">{helper}</span>
      </div>
    </article>
  )
}

function DetailStat({ label, value, warn = false }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className={`dash-stat${warn ? ' dash-stat--warn' : ''}`}>
      <span>{label}</span>
      <strong><AnimatedNumber value={value} /></strong>
    </div>
  )
}

function VolumeChart({ volume }: { volume: DemoOverview['processing_volume'] }) {
  const days = volume.slice(-7)
  if (days.length === 0) {
    return <p className="dash-empty">No processing activity in this dataset yet.</p>
  }
  const peak = Math.max(1, ...days.map((day) => day.rows_loaded))

  return (
    <ol className="dash-chart" aria-label="Rows loaded per day">
      {days.map((day, index) => {
        const date = new Date(`${day.date}T00:00:00`)
        const weekday = Number.isNaN(date.getTime())
          ? day.date
          : date.toLocaleDateString('en-GB', { weekday: 'short' })
        const height = Math.max(6, Math.round((day.rows_loaded / peak) * 100))
        return (
          <li
            className="dash-bar"
            key={day.date}
            title={`${weekday}: ${formatInteger(day.rows_loaded)} rows loaded across ${pluralize(day.runs, 'run')}`}
          >
            <span className="dash-bar__value">{formatInteger(day.rows_loaded)}</span>
            <span className="dash-bar__track">
              <span className="dash-bar__fill" style={{ height: `${height}%`, animationDelay: `${index * 70}ms` }} />
            </span>
            <span className="dash-bar__label">{weekday}</span>
          </li>
        )
      })}
    </ol>
  )
}
