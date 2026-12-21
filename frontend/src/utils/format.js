const currencyFormatter = new Intl.NumberFormat('en-KE', {
  style: 'currency',
  currency: 'KES',
  maximumFractionDigits: 2,
})

const integerFormatter = new Intl.NumberFormat('en-KE')

export function formatCurrency(value) {
  const amount = Number(value)
  return Number.isFinite(amount) ? currencyFormatter.format(amount) : '—'
}

export function formatInteger(value) {
  const amount = Number(value)
  return Number.isFinite(amount) ? integerFormatter.format(amount) : '—'
}

export function formatDate(value, options = {}) {
  if (!value) return '—'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'

  return new Intl.DateTimeFormat('en-KE', {
    dateStyle: 'medium',
    timeStyle: 'short',
    ...options,
  }).format(date)
}

export function getRunStatusLabel(status) {
  const labels = {
    processing: 'Processing',
    completed: 'Completed',
    partial_submission: 'Partial submission',
    failed: 'Failed',
  }

  return labels[status] || 'Unknown'
}

export function getExceptionLabel(type) {
  const labels = {
    rejected: 'Rejected',
    duplicate: 'Duplicate',
    conflict: 'Conflict',
  }

  return labels[type] || 'Other'
}
