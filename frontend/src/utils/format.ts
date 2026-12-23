import type { RunException, RunStatus } from '../api/types'

const currencyFormatter = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
})

const integerFormatter = new Intl.NumberFormat('en-KE')

export function formatCurrency(value: number | string | null | undefined) {
  const amount = Number(value)
  return Number.isFinite(amount) ? currencyFormatter.format(amount) : '—'
}

export function formatInteger(value: number | string | null | undefined) {
  const amount = Number(value)
  return Number.isFinite(amount) ? integerFormatter.format(amount) : '—'
}

export function formatDate(
  value: string | Date | null | undefined,
  options: Intl.DateTimeFormatOptions = {},
) {
  if (!value) return '—'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'

  return new Intl.DateTimeFormat('en-KE', {
    dateStyle: 'medium',
    timeStyle: 'short',
    ...options,
  }).format(date)
}

export function getRunStatusLabel(status: RunStatus | string) {
  const labels: Record<string, string> = {
    draft: 'Draft',
    processing: 'Processing',
    completed: 'Completed',
    partial_submission: 'Partial submission',
    failed: 'Failed',
    correction_pending: 'Correction pending',
  }

  return labels[status] || 'Unknown'
}

export function getExceptionLabel(type: RunException['exception_type'] | string) {
  const labels: Record<string, string> = {
    rejected: 'Rejected',
    duplicate: 'Duplicate',
    conflict: 'Conflict',
  }

  return labels[type] || 'Other'
}
