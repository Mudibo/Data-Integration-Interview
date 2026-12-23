import { jsPDF } from 'jspdf'
import autoTable from 'jspdf-autotable'
import {
  formatDate,
  formatInteger,
  getExceptionLabel,
  getRunStatusLabel,
} from './format'
import type { Run, RunException } from '../api/types'

declare module 'jspdf' {
  interface jsPDF {
    lastAutoTable: { finalY: number }
  }
}

const BRAND: [number, number, number] = [13, 35, 242]
const INK: [number, number, number] = [0, 0, 0]
const MUTED: [number, number, number] = [0, 0, 0]
const LIGHT: [number, number, number] = [242, 245, 251]

function drawMetric(
  doc: jsPDF,
  x: number,
  y: number,
  width: number,
  label: string,
  value: string,
) {
  doc.setFillColor(...LIGHT)
  doc.roundedRect(x, y, width, 19, 2, 2, 'F')
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(7)
  doc.setTextColor(...MUTED)
  doc.text(label.toUpperCase(), x + 4, y + 6)
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(12)
  doc.setTextColor(...INK)
  doc.text(String(value), x + 4, y + 14)
}

function drawFooter(doc: jsPDF) {
  const pageCount = doc.getNumberOfPages()
  for (let page = 1; page <= pageCount; page += 1) {
    doc.setPage(page)
    const pageHeight = doc.internal.pageSize.getHeight()
    const pageWidth = doc.internal.pageSize.getWidth()
    doc.setDrawColor(225, 230, 239)
    doc.line(14, pageHeight - 15, pageWidth - 14, pageHeight - 15)
    doc.setFont('helvetica', 'normal')
    doc.setFontSize(7)
    doc.setTextColor(...MUTED)
    doc.text('CONFIDENTIAL PAYROLL INFORMATION', 14, pageHeight - 9)
    doc.text(`Page ${page} of ${pageCount}`, pageWidth - 14, pageHeight - 9, {
      align: 'right',
    })
  }
}

function buildExceptionRows(exceptions: RunException[]): string[][] {
  if (exceptions.length === 0) {
    return [['—', 'No exceptions recorded', '—', '—', '—']]
  }

  return exceptions.map((exception) => [
    formatInteger(exception.line_number),
    getExceptionLabel(exception.exception_type),
    exception.kra_pin || '—',
    exception.period || '—',
    exception.reason || '—',
  ])
}

function buildBatchRows(batches: Run['gateway_batches']): string[][] {
  if (batches.length === 0) {
    return [['—', 'No gateway batches recorded', '—', '—', '—', '—']]
  }

  return batches.map((batch) => [
    formatInteger(batch.batch_index + 1),
    batch.status,
    formatInteger(batch.accepted_count + batch.rejected_count),
    formatInteger(batch.accepted_count),
    formatInteger(batch.rejected_count),
    batch.receipt || batch.error_message || '—',
  ])
}

export function createPayrollReport(run: Run, exceptions: RunException[]) {
  const doc = new jsPDF({ format: 'a4', unit: 'mm' })
  const pageWidth = doc.internal.pageSize.getWidth()
  const margin = 14
  const contentWidth = pageWidth - margin * 2
  doc.setProperties({
    title: `Payroll report - ${run.filename}`,
    subject: `Payroll run ${run.id}`,
    author: 'Etaxfiler',
  })

  doc.setFillColor(...BRAND)
  doc.rect(0, 0, pageWidth, 31, 'F')
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(15)
  doc.setTextColor(255, 255, 255)
  doc.text('ETAXFILER', margin, 13)
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(8)
  doc.text('PAYROLL PROCESSING REPORT', margin, 22)
  doc.text(`Generated ${formatDate(new Date().toISOString())}`, pageWidth - margin, 17, {
    align: 'right',
  })

  doc.setTextColor(...INK)
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(16)
  doc.text('Run summary', margin, 43)
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(9)
  doc.setTextColor(...MUTED)
  doc.text(`File: ${run.filename}`, margin, 50)
  doc.text(`Run ID: ${run.id}`, margin, 56)
  doc.text(`Uploaded: ${formatDate(run.created_at)}`, margin, 62)
  doc.text(`Status: ${getRunStatusLabel(run.status)}`, pageWidth - margin, 50, {
    align: 'right',
  })

  const metrics: Array<[string, number]> = [
    ['Rows read', run.rows_read],
    ['Loaded', run.rows_loaded],
    ['Rejected', run.rows_rejected],
    ['Duplicates', run.duplicates_dropped],
    ['Conflicts', run.conflicts],
  ]
  const metricGap = 3
  const metricWidth = (contentWidth - metricGap * (metrics.length - 1)) / metrics.length
  const metricY = 70
  metrics.forEach(([label, value], index) => {
    drawMetric(
      doc,
      margin + (metricWidth + metricGap) * index,
      metricY,
      metricWidth,
      label,
      formatInteger(value),
    )
  })

  doc.setFont('helvetica', 'bold')
  doc.setFontSize(11)
  doc.setTextColor(...INK)
  doc.text('Data quality exceptions', margin, 101)
  autoTable(doc, {
    startY: 105,
    margin: { left: margin, right: margin, bottom: 20 },
    head: [['CSV line', 'Type', 'KRA PIN', 'Period', 'Reason']],
    body: buildExceptionRows(exceptions),
    theme: 'grid',
    styles: {
      font: 'helvetica',
      fontSize: 7,
      cellPadding: 2.2,
      textColor: INK,
      lineColor: [225, 230, 239],
      overflow: 'linebreak',
    },
    headStyles: {
      fillColor: BRAND,
      textColor: [255, 255, 255],
      fontStyle: 'bold',
    },
    alternateRowStyles: { fillColor: [249, 250, 253] },
    columnStyles: {
      0: { cellWidth: 17 },
      1: { cellWidth: 24 },
      2: { cellWidth: 29 },
      3: { cellWidth: 21 },
      4: { cellWidth: 'auto' },
    },
  })

  const exceptionEndY = doc.lastAutoTable.finalY
  const batchHeadingY = exceptionEndY + 11
  if (batchHeadingY > doc.internal.pageSize.getHeight() - 28) {
    doc.addPage()
    doc.setPage(doc.getNumberOfPages())
    doc.setFont('helvetica', 'bold')
    doc.setFontSize(11)
    doc.setTextColor(...INK)
    doc.text('Gateway submission batches', margin, 20)
    autoTable(doc, {
      startY: 24,
      margin: { left: margin, right: margin, bottom: 20 },
      head: [['Batch', 'Status', 'Records', 'Accepted', 'Rejected', 'Receipt / note']],
      body: buildBatchRows(run.gateway_batches || []),
      theme: 'grid',
      styles: {
        font: 'helvetica',
        fontSize: 7,
        cellPadding: 2.2,
        textColor: INK,
        lineColor: [225, 230, 239],
        overflow: 'linebreak',
      },
      headStyles: { fillColor: BRAND, textColor: [255, 255, 255] },
      alternateRowStyles: { fillColor: [249, 250, 253] },
    })
  } else {
    doc.setFont('helvetica', 'bold')
    doc.setFontSize(11)
    doc.setTextColor(...INK)
    doc.text('Gateway submission batches', margin, batchHeadingY)
    autoTable(doc, {
      startY: batchHeadingY + 4,
      margin: { left: margin, right: margin, bottom: 20 },
      head: [['Batch', 'Status', 'Records', 'Accepted', 'Rejected', 'Receipt / note']],
      body: buildBatchRows(run.gateway_batches || []),
      theme: 'grid',
      styles: {
        font: 'helvetica',
        fontSize: 7,
        cellPadding: 2.2,
        textColor: INK,
        lineColor: [225, 230, 239],
        overflow: 'linebreak',
      },
      headStyles: { fillColor: BRAND, textColor: [255, 255, 255] },
      alternateRowStyles: { fillColor: [249, 250, 253] },
    })
  }

  drawFooter(doc)
  return doc
}

export function downloadPayrollReport(run: Run, exceptions: RunException[]) {
  const doc = createPayrollReport(run, exceptions)
  const safeFilename = run.filename.replace(/[<>:"/\\|?*]+/g, '-').replace(/\.csv$/i, '')
  doc.save(`${safeFilename || 'payroll-run'}-report.pdf`)
}
