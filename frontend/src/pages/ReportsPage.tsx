import { useState } from 'react'
import { Download, FileText } from 'lucide-react'
import { getRun, getRunExceptions } from '../api/runs'
import type { RunSummary } from '../api/types'
import StatusBadge from '../components/StatusBadge'
import { formatDate } from '../utils/format'

export default function ReportsPage({
  runs,
  onDownloaded,
}: {
  runs: RunSummary[]
  onDownloaded: (message: string) => void
}) {
  const [selectedId, setSelectedId] = useState('')
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState('')

  const selectedRun =
    runs.find((run) => run.id === selectedId) || runs[0] || null

  async function handleDownload() {
    if (!selectedRun) return

    setDownloading(true)
    setError('')

    try {
      const [run, exceptions] = await Promise.all([
        getRun(selectedRun.id),
        getRunExceptions(selectedRun.id),
      ])
      const { downloadPayrollReport } = await import('../utils/pdfReport')
      downloadPayrollReport(run, exceptions)
      onDownloaded(`${run.filename} report downloaded.`)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not create the report.')
    } finally {
      setDownloading(false)
    }
  }

  return (
    <main className="page-content">
      <div className="page-heading page-heading--compact">
        <div>
          <p className="eyebrow">EXPORTS</p>
          <h1>Payroll reports</h1>
          <p>Download a polished PDF report for a payroll run.</p>
        </div>
      </div>

      <section className="card reports-card">
        <div className="reports-card__icon">
          <FileText size={23} />
        </div>
        <div className="reports-card__content">
          <h2>Run report</h2>
          <p>
            Includes run totals, validation exceptions, and persisted gateway
            batch receipts. Raw payroll rows are not included.
          </p>

          {runs.length === 0 ? (
            <div className="empty-state empty-state--compact">
              <strong>No runs are available to report on.</strong>
              <p>Upload a payroll file to generate its report.</p>
            </div>
          ) : (
            <>
              <label className="report-select-label" htmlFor="report-run">
                Choose a recent run
              </label>
              <select
                className="report-run-select"
                id="report-run"
                onChange={(event) => setSelectedId(event.target.value)}
                value={selectedId}
              >
                {runs.map((run) => (
                  <option value={run.id} key={run.id}>
                    {run.filename} — {formatDate(run.created_at)}
                  </option>
                ))}
              </select>

              {selectedRun && (
                <div className="report-preview">
                  <div>
                    <span className="report-preview__label">SELECTED RUN</span>
                    <strong>{selectedRun.filename}</strong>
                    <small>
                      {selectedRun.rows_loaded} loaded · {selectedRun.rows_rejected}{' '}
                      rejected · {selectedRun.conflicts} conflicts
                    </small>
                  </div>
                  <StatusBadge status={selectedRun.status} />
                </div>
              )}

              {error && (
                <div className="inline-error" role="alert">
                  {error}
                </div>
              )}

              <button
                className="button button--primary"
                disabled={!selectedRun || downloading}
                onClick={handleDownload}
                type="button"
              >
                {downloading ? (
                  <span className="spinner spinner--light" />
                ) : (
                  <Download size={17} />
                )}
                {downloading ? 'Preparing PDF…' : 'Download PDF report'}
              </button>
              <p className="form-hint">
                Reports are generated in your browser and saved as a PDF.
              </p>
            </>
          )}
        </div>
      </section>
    </main>
  )
}
