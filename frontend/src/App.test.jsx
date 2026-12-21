import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import {
  getEmployeeSummary,
  getRun,
  getRunExceptions,
  listRuns,
  retryRunSubmission,
  uploadPayrollFile,
} from './api/runs'

vi.mock('./api/runs', () => ({
  getEmployeeSummary: vi.fn(),
  getRun: vi.fn(),
  getRunExceptions: vi.fn(),
  listRuns: vi.fn(),
  retryRunSubmission: vi.fn(),
  uploadPayrollFile: vi.fn(),
}))

const runSummary = {
  id: 'run-2026-11',
  filename: 'november-payroll.csv',
  status: 'partial_submission',
  rows_read: 12,
  rows_loaded: 9,
  rows_rejected: 2,
  duplicates_dropped: 0,
  conflicts: 1,
  created_at: '2026-11-30T10:42:00Z',
  completed_at: '2026-11-30T10:43:00Z',
}

const runDetail = {
  ...runSummary,
  file_hash: 'test-hash',
  gateway_batches: [
    {
      id: 8,
      run_id: runSummary.id,
      batch_index: 0,
      status: 'failed',
      attempts: 3,
      accepted_count: 7,
      rejected_count: 0,
      receipt: null,
      error_message: 'Gateway unavailable',
    },
  ],
}

const exception = {
  id: 1,
  run_id: runSummary.id,
  line_number: 4,
  exception_type: 'rejected',
  kra_pin: null,
  period: '2026-11',
  gross_salary: '50000.00',
  reason: 'Missing KRA PIN',
  raw_row: {},
  created_at: '2026-11-30T10:42:00Z',
}

function makeRunPage(items = [runSummary]) {
  return { items, total: items.length, limit: 20, offset: 0 }
}

describe('payroll dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    listRuns.mockResolvedValue(makeRunPage())
    getRun.mockResolvedValue(runDetail)
    getRunExceptions.mockResolvedValue([exception])
    retryRunSubmission.mockResolvedValue({
      ...runDetail,
      status: 'completed',
      gateway_batches: [
        { ...runDetail.gateway_batches[0], status: 'submitted', receipt: 'RCPT-1' },
      ],
    })
    uploadPayrollFile.mockResolvedValue(runDetail)
  })

  it('loads run history and opens detail with a retry action', async () => {
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Hello, Admin' })).toBeVisible()
    expect(
      screen.getByRole('button', { name: 'Open november-payroll.csv' }),
    ).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Payroll runs' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open november-payroll.csv' }))

    const dialog = await screen.findByRole('dialog', { name: 'november-payroll.csv' })
    expect(within(dialog).getByText('Missing KRA PIN')).toBeVisible()
    expect(within(dialog).getByText('Gateway unavailable')).toBeVisible()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Retry submission' }))

    await waitFor(() => expect(retryRunSubmission).toHaveBeenCalledWith(runSummary.id))
    expect(await screen.findByText('Outstanding gateway batches have been retried.')).toBeVisible()
    expect(listRuns).toHaveBeenCalledTimes(2)
  })

  it('shows a recoverable error when the API cannot load run history', async () => {
    listRuns.mockRejectedValueOnce(new Error('Payroll API is unavailable'))

    render(<App />)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Payroll API is unavailable',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(listRuns).toHaveBeenCalledTimes(2))
  })

  it('collapses the sidebar and starts an upload from the dialog', async () => {
    render(<App />)
    await screen.findByRole('heading', { name: 'Hello, Admin' })

    expect(
      screen.getAllByRole('button', { name: 'Upload payroll' }),
    ).toHaveLength(1)
    expect(
      screen.queryByRole('button', { name: 'Upload payroll file' }),
    ).not.toBeInTheDocument()

    const collapseButton = screen.getByRole('button', { name: 'Collapse sidebar' })
    fireEvent.click(collapseButton)
    expect(document.querySelector('.sidebar')).toHaveClass('sidebar--collapsed')

    fireEvent.click(screen.getByRole('button', { name: 'Upload payroll' }))
    const dialog = screen.getByRole('dialog', { name: 'Upload payroll file' })
    const file = new File(
      ['employee_id,full_name,kra_pin,period,gross_salary'],
      'new-payroll.csv',
      { type: 'text/csv' },
    )
    fireEvent.change(within(dialog).getByLabelText('Choose a payroll CSV file'), {
      target: { files: [file] },
    })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Upload and process' }))

    await waitFor(() => expect(uploadPayrollFile).toHaveBeenCalledWith(file))
    expect(await screen.findByText('Payroll run started for november-payroll.csv.')).toBeVisible()
    expect(getRun).toHaveBeenCalledWith(runDetail.id)
  })

  it('looks up an employee and displays their monthly payroll record', async () => {
    getEmployeeSummary.mockResolvedValue({
      kra_pin: 'A111111111B',
      record_count: 1,
      total_gross_salary: '50000.00',
      total_nssf: '3000.00',
      total_shif: '750.00',
      total_housing_levy: '750.00',
      total_taxable_pay: '45500.00',
      total_tax_before_relief: '7200.00',
      total_personal_relief: '2400.00',
      total_paye: '4800.00',
      records: [
        {
          employee_id: 'E100',
          full_name: 'Jane Doe',
          period: '2026-11',
          gross_salary: '50000.00',
          nssf: '3000.00',
          shif: '750.00',
          housing_levy: '750.00',
          taxable_pay: '45500.00',
          tax_before_relief: '7200.00',
          personal_relief: '2400.00',
          paye: '4800.00',
        },
      ],
    })

    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Employees' }))
    fireEvent.change(screen.getByLabelText('KRA PIN'), {
      target: { value: 'A111111111B' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search employee' }))

    expect(await screen.findByText('A111111111B')).toBeVisible()
    expect(screen.getByText('2026-11')).toBeVisible()
    expect(getEmployeeSummary).toHaveBeenCalledWith('A111111111B')
  })

  it('moves through paginated run history', async () => {
    const firstPageItems = Array.from({ length: 20 }, (_, index) => ({
      ...runSummary,
      id: `page-${index + 1}`,
      filename: `payroll-${index + 1}.csv`,
    }))
    const lastRun = {
      ...runSummary,
      id: 'page-21',
      filename: 'payroll-21.csv',
    }
    listRuns
      .mockResolvedValueOnce({
        items: firstPageItems,
        total: 21,
        limit: 20,
        offset: 0,
      })
      .mockResolvedValueOnce({
        items: [lastRun],
        total: 21,
        limit: 20,
        offset: 20,
      })

    render(<App />)
    await screen.findByRole('heading', { name: 'Hello, Admin' })
    expect(screen.getByText('Payroll overview')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Payroll runs' }))
    expect(screen.getByText('Run history')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))

    expect(
      await screen.findByRole('button', { name: 'Open payroll-21.csv' }),
    ).toBeVisible()
    expect(listRuns).toHaveBeenLastCalledWith({ limit: 20, offset: 20 })
  })

  it('prioritizes the full attention count and tucks activity behind a disclosure', async () => {
    const attentionRuns = Array.from({ length: 4 }, (_, index) => ({
      ...runSummary,
      id: `attention-${index + 1}`,
      filename: `attention-${index + 1}.csv`,
    }))
    listRuns.mockResolvedValueOnce(makeRunPage(attentionRuns))

    render(<App />)

    expect(
      await screen.findByRole('heading', {
        name: '4 recent runs need attention',
      }),
    ).toBeVisible()
    expect(screen.getByText('Latest 4 runs')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Review runs' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Run health' })).toBeNull()
    expect(screen.getByText('View processing volume')).toBeVisible()
    expect(
      document.querySelector('details.activity-disclosure'),
    ).not.toHaveAttribute('open')
  })

  it('opens and closes the sliding navigation on mobile', async () => {
    const originalWidth = window.innerWidth
    Object.defineProperty(window, 'innerWidth', {
      configurable: true,
      value: 1024,
    })

    render(<App />)
    await screen.findByRole('heading', { name: 'Hello, Admin' })
    fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
    Object.defineProperty(window, 'innerWidth', {
      configurable: true,
      value: 390,
    })
    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
    expect(document.querySelector('.sidebar')).toHaveClass('sidebar--mobile-open')
    expect(screen.getByRole('button', { name: 'Payroll runs' })).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Employees' }))
    expect(document.querySelector('.sidebar')).not.toHaveClass(
      'sidebar--mobile-open',
    )
    Object.defineProperty(window, 'innerWidth', {
      configurable: true,
      value: originalWidth,
    })
  })
})
