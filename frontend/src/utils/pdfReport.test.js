import { describe, expect, it } from 'vitest'
import { createPayrollReport } from './pdfReport'

describe('createPayrollReport', () => {
  const run = {
    id: 'run-1',
    filename: 'November payroll.csv',
    status: 'partial_submission',
    rows_read: 2,
    rows_loaded: 1,
    rows_rejected: 1,
    duplicates_dropped: 0,
    conflicts: 0,
    created_at: '2026-11-30T10:42:00Z',
    gateway_batches: [
      {
        batch_index: 0,
        status: 'submitted',
        record_count: 1,
        accepted_count: 1,
        rejected_count: 0,
        receipt: 'RCPT-TEST-001',
      },
    ],
  }

  it('creates a valid PDF for a run with an empty audit trail', () => {
    const report = createPayrollReport(
      {
        ...run,
        status: 'completed',
        rows_read: 1,
        rows_loaded: 1,
        rows_rejected: 0,
        gateway_batches: [],
      },
      [],
    )

    expect(report.output().startsWith('%PDF-')).toBe(true)
  })

  it('includes audit details without exporting raw payroll rows', () => {
    const report = createPayrollReport(run, [
      {
        line_number: 4,
        exception_type: 'rejected',
        kra_pin: null,
        period: '2026-11',
        reason: 'Missing KRA PIN',
        raw_row: { full_name: 'PRIVATE-ROW-CONTENT' },
      },
    ])
    const output = report.output()

    expect(output).toContain('Missing KRA PIN')
    expect(output).toContain('RCPT-TEST-001')
    expect(output).not.toContain('PRIVATE-ROW-CONTENT')
  })

})
