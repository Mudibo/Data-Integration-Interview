import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DemoPage from './DemoPage'
import {
  getDemoOverview,
  getDemoRun,
  getDemoSampleReport,
  listDemoRuns,
} from '../api/demo'
import type {
  DemoOverview,
  DemoRunDetail,
  DemoRunSummary,
} from '../api/types'

vi.mock('../api/demo', () => ({
  getDemoOverview: vi.fn(),
  getDemoRun: vi.fn(),
  getDemoSampleReport: vi.fn(),
  listDemoRuns: vi.fn(),
}))

const demoRun: DemoRunSummary = {
  id: 'demo-run-1',
  filename: 'synthetic-payroll-001.csv',
  status: 'completed',
  rows_read: 120,
  rows_loaded: 118,
  rows_rejected: 2,
  duplicates_dropped: 0,
  conflicts: 0,
  created_at: '2026-11-30T10:42:00Z',
  completed_at: '2026-11-30T10:43:00Z',
}

const overview: DemoOverview = {
  total_runs: 1,
  completed_runs: 1,
  partial_submission_runs: 0,
  failed_runs: 0,
  rows_read: 120,
  rows_loaded: 118,
  rows_rejected: 2,
  processing_volume: [{ date: '2026-11-30', runs: 1, rows_loaded: 118 }],
}

const demoDetail: DemoRunDetail = {
  ...demoRun,
  validation_examples: ['A sample row was missing a required field.'],
  gateway_receipts: [
    {
      batch_index: 0,
      status: 'submitted',
      accepted_count: 118,
      rejected_count: 0,
      receipt: 'MOCK-RECEIPT-001',
    },
  ],
}

describe('public demo', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getDemoOverview).mockResolvedValue(overview)
    vi.mocked(listDemoRuns).mockResolvedValue({
      items: [demoRun],
      total: 1,
      limit: 20,
      offset: 0,
    })
    vi.mocked(getDemoRun).mockResolvedValue(demoDetail)
    vi.mocked(getDemoSampleReport).mockResolvedValue('# Synthetic report')
  })

  it('exposes only read-only synthetic browsing and sanitized details', async () => {
    render(<DemoPage />)

    expect(screen.getByText('Demo data — read only')).toBeVisible()
    expect(await screen.findByText('synthetic-payroll-001.csv')).toBeVisible()
    expect(screen.queryByRole('button', { name: /upload payroll/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /retry submission/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Employee lookup' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'View' }))
    expect(await screen.findByRole('heading', { name: 'synthetic-payroll-001.csv' })).toBeVisible()
    expect(screen.getByText('A sample row was missing a required field.')).toBeVisible()
    expect(screen.getByText(/MOCK-RECEIPT-001/)).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Preview sample report' }))
    expect(await screen.findByText('# Synthetic report')).toBeVisible()
  })

  it('collapses and expands the sidebar from the top bar toggle', async () => {
    const { container } = render(<DemoPage />)
    await screen.findByText('synthetic-payroll-001.csv')

    const collapse = screen.getByRole('button', { name: 'Collapse sidebar' })
    expect(collapse).toHaveAttribute('aria-expanded', 'true')
    expect(collapse).toHaveAttribute('aria-controls', 'demo-sidebar')

    fireEvent.click(collapse)
    expect(container.querySelector('.dash')).toHaveClass('dash--collapsed')
    const expand = screen.getByRole('button', { name: 'Expand sidebar' })
    expect(expand).toHaveAttribute('aria-expanded', 'false')
    // Labels stay in the accessibility tree while visually collapsed.
    expect(within(container.querySelector('#demo-sidebar') as HTMLElement).getByRole('link', { name: 'Sample runs' })).toBeInTheDocument()

    fireEvent.click(expand)
    expect(container.querySelector('.dash')).not.toHaveClass('dash--collapsed')
    expect(screen.getByRole('button', { name: 'Collapse sidebar' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('sends deferred search and status filters to the demo API', async () => {
    render(<DemoPage />)
    await screen.findByText('synthetic-payroll-001.csv')
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search demo run history' }), {
      target: { value: 'demo-2026' },
    })
    fireEvent.change(screen.getByRole('combobox', { name: 'Filter demo runs by status' }), {
      target: { value: 'failed' },
    })

    await waitFor(() =>
      expect(listDemoRuns).toHaveBeenLastCalledWith({
        limit: 20,
        offset: 0,
        search: 'demo-2026',
        status: 'failed',
      }),
    )
  })
})
