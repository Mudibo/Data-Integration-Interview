import { jsPDF } from 'jspdf'
import type { DemoRunDetail } from '../api/types'
import { formatDate, formatInteger } from './format'

export function downloadDemoReport(run: DemoRunDetail): void {
  const document = new jsPDF({ format: 'a4', unit: 'mm' })
  const left = 16
  document.setFillColor(16, 26, 52)
  document.rect(0, 0, 210, 34, 'F')
  document.setTextColor(255, 255, 255)
  document.setFont('helvetica', 'bold')
  document.setFontSize(16)
  document.text('ETAXFILER · PUBLIC DEMO', left, 15)
  document.setFont('helvetica', 'normal')
  document.setFontSize(9)
  document.text('DEMO DATA — READ ONLY · ALL DATA IS SYNTHETIC', left, 25)
  document.setTextColor(0, 0, 0)
  document.setFont('helvetica', 'bold')
  document.setFontSize(14)
  document.text('Synthetic run report', left, 48)
  document.setFont('helvetica', 'normal')
  document.setFontSize(10)
  document.text(`File: ${run.filename}`, left, 58)
  document.text(`Run ID: ${run.id}`, left, 65)
  document.text(`Status: ${run.status}`, left, 72)
  document.text(`Created: ${formatDate(run.created_at)}`, left, 79)
  const metrics = [
    `Rows read: ${formatInteger(run.rows_read)}`,
    `Rows loaded: ${formatInteger(run.rows_loaded)}`,
    `Rows rejected: ${formatInteger(run.rows_rejected)}`,
    `Duplicates: ${formatInteger(run.duplicates_dropped)}`,
    `Conflicts: ${formatInteger(run.conflicts)}`,
  ]
  document.setFont('helvetica', 'bold')
  document.text('Summary', left, 94)
  document.setFont('helvetica', 'normal')
  metrics.forEach((metric, index) => document.text(metric, left, 103 + index * 7))

  const validationTop = 145
  document.setFont('helvetica', 'bold')
  document.text('Generic validation examples', left, validationTop)
  document.setFont('helvetica', 'normal')
  const examples =
    run.validation_examples.length > 0
      ? run.validation_examples
      : ['No validation examples for this run.']
  examples.forEach((message, index) => {
    document.text(`• ${message}`, left, validationTop + 9 + index * 7, {
      maxWidth: 175,
    })
  })

  const receiptTop = validationTop + 23 + examples.length * 7
  document.setFont('helvetica', 'bold')
  document.text('Mock gateway receipts', left, receiptTop)
  document.setFont('helvetica', 'normal')
  const receipts =
    run.gateway_receipts.length > 0
      ? run.gateway_receipts
      : [{ batch_index: 0, status: 'failed' as const, accepted_count: 0, rejected_count: 0, receipt: 'No mock receipt' }]
  receipts.forEach((receipt, index) => {
    document.text(
      `Batch ${receipt.batch_index + 1}: ${receipt.status} · ${receipt.accepted_count} accepted · ${receipt.rejected_count} rejected · ${receipt.receipt || '—'}`,
      left,
      receiptTop + 9 + index * 7,
      { maxWidth: 178 },
    )
  })
  document.setFontSize(8)
  document.setTextColor(90, 90, 90)
  document.text(
    'Synthetic demonstration only. No employee-level payroll data is included.',
    left,
    Math.min(280, receiptTop + 18 + receipts.length * 7),
    { maxWidth: 178 },
  )
  document.save(`${run.id}-demo-report.pdf`)
}
