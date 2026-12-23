import { ChevronRight, FileSpreadsheet } from 'lucide-react'
import type { RunSummary } from '../api/types'
import StatusBadge from './StatusBadge'
import { formatDate, formatInteger } from '../utils/format'

function RunRow({ run, onSelect }: { run: RunSummary; onSelect: (run: RunSummary) => void }) {
  const exceptionCount = run.rows_rejected + run.conflicts

  return (
    <tr>
      <td>
        <button
          className="run-table__file-link"
          type="button"
          onClick={() => onSelect(run)}
          aria-label={`Open ${run.filename}`}
        >
          <span className="file-icon">
            <FileSpreadsheet size={16} />
          </span>
          <span className="run-table__filename">{run.filename}</span>
        </button>
      </td>
      <td>
        <span className="run-table__count">
          {formatInteger(run.rows_loaded)} / {formatInteger(run.rows_read)}
        </span>
        <small className="run-table__subtext">loaded / read</small>
      </td>
      <td>
        {exceptionCount > 0 ? (
          <span className="exception-count">{formatInteger(exceptionCount)}</span>
        ) : (
          <span className="run-table__quiet">None</span>
        )}
      </td>
      <td>
        <StatusBadge status={run.status} />
      </td>
      <td className="run-table__date">{formatDate(run.created_at)}</td>
      <td>
        <button
          className="icon-button run-table__open"
          type="button"
          onClick={() => onSelect(run)}
          aria-label={`View details for ${run.filename}`}
        >
          <ChevronRight size={18} />
        </button>
      </td>
    </tr>
  )
}

interface RunTableProps {
  runs: RunSummary[]
  onSelect: (run: RunSummary) => void
  loading?: boolean
  emptyTitle?: string
  emptyMessage?: string
}

export default function RunTable({
  runs,
  onSelect,
  loading = false,
  emptyTitle = 'No payroll runs yet',
  emptyMessage = 'Upload a payroll CSV to see its processing history here.',
}: RunTableProps) {
  if (loading) {
    return (
      <div className="table-state" role="status" aria-live="polite">
        <span className="spinner" />
        Loading payroll runs…
      </div>
    )
  }

  if (runs.length === 0) {
    return (
      <div className="empty-state">
        <span className="empty-state__icon">
          <FileSpreadsheet size={22} />
        </span>
        <strong>{emptyTitle}</strong>
        <p>{emptyMessage}</p>
      </div>
    )
  }

  return (
    <div className="table-scroll">
      <table className="run-table">
        <thead>
          <tr>
            <th scope="col">FILE</th>
            <th scope="col">ROWS LOADED</th>
            <th scope="col">EXCEPTIONS</th>
            <th scope="col">STATUS</th>
            <th scope="col">UPLOADED</th>
            <th scope="col">
              <span className="sr-only">Open run</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <RunRow key={run.id} run={run} onSelect={onSelect} />
          ))}
        </tbody>
      </table>
    </div>
  )
}
