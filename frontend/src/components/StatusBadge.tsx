import { getRunStatusLabel } from '../utils/format'
import type { RunStatus } from '../api/types'

export default function StatusBadge({ status }: { status: RunStatus }) {
  return (
    <span className={`status-badge status-badge--${status}`}>
      <span className="status-badge__dot" aria-hidden="true" />
      {getRunStatusLabel(status)}
    </span>
  )
}
