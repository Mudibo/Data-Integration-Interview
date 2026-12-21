import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Download,
  RotateCw,
  X,
} from 'lucide-react'
import { getRun, getRunExceptions, retryRunSubmission } from '../api/runs'
import StatusBadge from './StatusBadge'
import {
  formatDate,
  formatInteger,
  getExceptionLabel,
} from '../utils/format'

function ExceptionTable({ exceptions }) {
  if (exceptions.length === 0) {
    return <p className="detail-empty">No row exceptions were recorded.</p>
  }

  return (
    <div className="table-scroll">
      <table className="data-table exception-table">
        <thead>
          <tr>
            <th scope="col">LINE</th>
            <th scope="col">TYPE</th>
            <th scope="col">KRA PIN</th>
            <th scope="col">PERIOD</th>
            <th scope="col">REASON</th>
          </tr>
        </thead>
        <tbody>
          {exceptions.map((exception) => (
            <tr key={exception.id}>
              <td>{formatInteger(exception.line_number)}</td>
              <td>
                <span
                  className={`exception-type exception-type--${exception.exception_type}`}
                >
                  {getExceptionLabel(exception.exception_type)}
                </span>
              </td>
              <td>{exception.kra_pin || '—'}</td>
              <td>{exception.period || '—'}</td>
              <td className="exception-table__reason">{exception.reason}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BatchList({ batches }) {
  if (batches.length === 0) {
    return <p className="detail-empty">No gateway batches were created for this run.</p>
  }

  return (
    <div className="batch-list">
      {batches.map((batch) => (
        <article className="batch-item" key={batch.id}>
          <div className="batch-item__main">
            <strong>Batch {formatInteger(batch.batch_index + 1)}</strong>
            <small>
              {formatInteger(batch.accepted_count)} accepted ·{' '}
              {formatInteger(batch.rejected_count)} rejected ·{' '}
              {formatInteger(batch.attempts)} attempts
            </small>
            {batch.receipt && (
              <small className="batch-item__receipt">Receipt {batch.receipt}</small>
            )}
            {batch.error_message && (
              <small className="batch-item__error">{batch.error_message}</small>
            )}
          </div>
          <span className={`batch-status batch-status--${batch.status}`}>
            {batch.status}
          </span>
        </article>
      ))}
    </div>
  )
}

export default function RunDetailsDrawer({
  runId,
  onClose,
  onRunUpdated,
  onNotify,
}) {
  const [details, setDetails] = useState({
    runId: '',
    run: null,
    exceptions: [],
    error: '',
    ready: false,
  })
  const [retrying, setRetrying] = useState(false)
  const [downloadingPdf, setDownloadingPdf] = useState(false)
  const [actionError, setActionError] = useState('')
  const currentDetails = details.runId === runId ? details : null
  const run = currentDetails?.run || null
  const exceptions = currentDetails?.exceptions || []
  const loading = !currentDetails || !currentDetails.ready
  const error = currentDetails?.error || actionError

  useEffect(() => {
    let active = true

    Promise.all([getRun(runId), getRunExceptions(runId)])
      .then(([runDetails, runExceptions]) => {
        if (!active) return
        setDetails({
          runId,
          run: runDetails,
          exceptions: runExceptions,
          error: '',
          ready: true,
        })
      })
      .catch((requestError) => {
        if (active) {
          setDetails({
            runId,
            run: null,
            exceptions: [],
            error: requestError.message,
            ready: true,
          })
        }
      })

    return () => {
      active = false
    }
  }, [runId])

  useEffect(() => {
    function handleEscape(event) {
      if (event.key === 'Escape' && !retrying) onClose()
    }

    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [onClose, retrying])

  const canRetry =
    run?.status === 'partial_submission' ||
    run?.gateway_batches?.some((batch) =>
      ['pending', 'failed'].includes(batch.status),
    )

  async function handleRetry() {
    setRetrying(true)
    setActionError('')

    try {
      const updatedRun = await retryRunSubmission(runId)
      setDetails((current) => ({
        ...current,
        run: updatedRun,
      }))
      onRunUpdated()
      onNotify('Outstanding gateway batches have been retried.')
    } catch (requestError) {
      setActionError(requestError.message)
    } finally {
      setRetrying(false)
    }
  }

  async function handlePdfDownload() {
    if (!run) return
    setDownloadingPdf(true)
    setActionError('')
    try {
      const { downloadPayrollReport } = await import('../utils/pdfReport')
      downloadPayrollReport(run, exceptions)
      onNotify('PDF report downloaded.')
    } catch (downloadError) {
      setActionError(`Could not create the PDF report: ${downloadError.message}`)
    } finally {
      setDownloadingPdf(false)
    }
  }

  return (
    <div
      className="dialog-backdrop dialog-backdrop--drawer"
      onClick={() => {
        if (!retrying) onClose()
      }}
    >
      <section
        className="details-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="run-details-title"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="details-drawer__header">
          <div>
            <p className="eyebrow">PAYROLL RUN DETAILS</p>
            <h2 id="run-details-title">
              {run?.filename || 'Run details'}
            </h2>
            {run && <StatusBadge status={run.status} />}
          </div>
          <button
            className="icon-button"
            type="button"
            onClick={onClose}
            disabled={retrying}
            aria-label="Close run details"
          >
            <X size={20} />
          </button>
        </header>

        <div className="details-drawer__content">
          {loading && (
            <div className="table-state" role="status">
              <span className="spinner" />
              Loading run details…
            </div>
          )}

          {error && (
            <div className="inline-error" role="alert">
              <AlertTriangle size={17} />
              {error}
            </div>
          )}

          {run && !loading && (
            <>
              <section className="detail-summary">
                <div>
                  <span>Rows read</span>
                  <strong>{formatInteger(run.rows_read)}</strong>
                </div>
                <div>
                  <span>Loaded</span>
                  <strong>{formatInteger(run.rows_loaded)}</strong>
                </div>
                <div>
                  <span>Rejected</span>
                  <strong>{formatInteger(run.rows_rejected)}</strong>
                </div>
                <div>
                  <span>Conflicts</span>
                  <strong>{formatInteger(run.conflicts)}</strong>
                </div>
              </section>

              <p className="detail-date">Uploaded {formatDate(run.created_at)}</p>

              <section className="detail-section">
                <div className="detail-section__heading">
                  <h3>Row exceptions</h3>
                  <span className="count-pill">{formatInteger(exceptions.length)}</span>
                </div>
                <ExceptionTable exceptions={exceptions} />
              </section>

              <section className="detail-section">
                <div className="detail-section__heading">
                  <h3>Gateway batches</h3>
                  <span className="count-pill">
                    {formatInteger(run.gateway_batches?.length || 0)}
                  </span>
                </div>
                <BatchList batches={run.gateway_batches || []} />
              </section>
            </>
          )}
        </div>

        {run && (
          <footer className="details-drawer__footer">
            <button
              className="button button--secondary"
              type="button"
              onClick={handlePdfDownload}
              disabled={loading || retrying || downloadingPdf}
            >
              {downloadingPdf ? (
                <span className="spinner" />
              ) : (
                <Download size={16} />
              )}
              {downloadingPdf ? 'Preparing PDF…' : 'Download PDF'}
            </button>
            {canRetry && (
              <button
                className="button button--primary"
                type="button"
                onClick={handleRetry}
                disabled={retrying || loading}
              >
                {retrying ? (
                  <span className="spinner spinner--light" />
                ) : (
                  <RotateCw size={16} />
                )}
                {retrying ? 'Retrying…' : 'Retry submission'}
              </button>
            )}
          </footer>
        )}
      </section>
    </div>
  )
}
