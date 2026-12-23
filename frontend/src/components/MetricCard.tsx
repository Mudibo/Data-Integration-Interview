import { ArrowUpRight } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export default function MetricCard({
  label,
  value,
  helper,
  icon: Icon,
  tone = 'blue',
  compact = false,
  onClick,
}: {
  label: string
  value: string | number
  helper?: string
  icon?: LucideIcon
  tone?: string
  compact?: boolean
  onClick?: () => void
}) {
  const content = (
    <>
      {Icon && (
        <span className={`metric-card__icon metric-card__icon--${tone}`}>
          <Icon size={19} strokeWidth={1.9} />
        </span>
      )}
      <span className="metric-card__label">{label}</span>
      <span className="metric-card__value">{value}</span>
      {helper && <span className="metric-card__helper">{helper}</span>}
      {onClick && <ArrowUpRight className="metric-card__arrow" size={16} />}
    </>
  )
  const className = [
    'metric-card',
    compact ? 'metric-card--compact' : '',
    onClick ? 'metric-card--interactive' : '',
  ]
    .filter(Boolean)
    .join(' ')

  if (!onClick) {
    return <article className={className}>{content}</article>
  }

  return (
    <button
      className={className}
      type="button"
      onClick={onClick}
    >
      {content}
    </button>
  )
}
