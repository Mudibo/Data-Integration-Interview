import { getRunStatusLabel } from '../utils/format'

export default function StatusBadge({ status }) {
  return (
    <span className={`status-badge status-badge--${status}`}>
      <span className="status-badge__dot" aria-hidden="true" />
      {getRunStatusLabel(status)}
    </span>
  )
}
