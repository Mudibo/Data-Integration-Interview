import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DraftRowsEditor from './DraftRowsEditor'
import { updateDraft } from '../api/runs'
import type { DraftRowInput, Run } from '../api/types'

vi.mock('../api/runs', () => ({
  updateDraft: vi.fn(),
}))

const draftRun: Run = {
  id: 'draft-1',
  filename: 'payroll.csv',
  status: 'draft',
  rows_read: 1,
  rows_loaded: 1,
  rows_rejected: 0,
  duplicates_dropped: 0,
  conflicts: 0,
  created_at: '2026-11-30T10:42:00Z',
  completed_at: null,
  file_hash: 'draft-hash',
  deleted_at: null,
  gateway_batches: [],
  draft_rows: [
    {
      id: 'row-1',
      row_order: 0,
      row_data: {
        employee_id: 'employee-1',
        full_name: 'Jane Doe',
        kra_pin: 'A111111111B',
        period: '2026-11',
        gross_salary: '50000.00',
      },
      validation_errors: [],
    },
  ],
}

function serverResponse(rows: DraftRowInput[]): Run {
  return {
    ...draftRun,
    draft_rows: rows.map((row, index) => ({
      id: row.row_id || `created-row-${index}`,
      row_order: index,
      row_data: row.data,
      validation_errors:
        row.data.employee_id === 'employee-1' ? ['Server validation'] : [],
    })),
  }
}

describe('DraftRowsEditor', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(updateDraft).mockImplementation(async (_runId, rows) =>
      serverResponse(rows),
    )
  })

  it('persists edits and undo through the API', async () => {
    render(<DraftRowsEditor run={draftRun} onSaved={vi.fn()} />)
    fireEvent.change(screen.getByLabelText('Employee ID for row row-1'), {
      target: { value: 'employee-2' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save draft' }))

    await waitFor(() =>
      expect(updateDraft).toHaveBeenCalledWith('draft-1', [
        {
          row_id: 'row-1',
          data: {
            employee_id: 'employee-2',
            full_name: 'Jane Doe',
            kra_pin: 'A111111111B',
            period: '2026-11',
            gross_salary: '50000.00',
          },
        },
      ]),
    )
    expect(await screen.findByText('Draft changes saved.')).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Undo last saved draft change' }))
    await waitFor(() => expect(updateDraft).toHaveBeenCalledTimes(2))
    expect(vi.mocked(updateDraft).mock.calls[1][1]).toEqual([
      {
        row_id: 'row-1',
        data: {
          employee_id: 'employee-1',
          full_name: 'Jane Doe',
          kra_pin: 'A111111111B',
          period: '2026-11',
          gross_salary: '50000.00',
        },
      },
    ])
    expect(await screen.findByText('Draft change undone and saved.')).toBeVisible()
    expect(screen.getByText('Server validation')).toBeVisible()
  })

  it('restores a removed row and reports the failed save', async () => {
    vi.mocked(updateDraft).mockRejectedValueOnce(new Error('API unavailable'))
    render(<DraftRowsEditor run={draftRun} onSaved={vi.fn()} />)

    fireEvent.click(screen.getByRole('button', { name: 'Remove row row-1' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Draft changes were not saved: API unavailable',
    )
    await waitFor(() =>
      expect(screen.getByLabelText('Employee ID for row row-1')).toHaveValue('employee-1'),
    )
  })
})
