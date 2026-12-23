import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminManagementPage from './AdminManagementPage'
import {
  createInvitation,
  listAdmins,
  listInvitations,
  revokeInvitation,
  setAdminActive,
} from '../api/auth'
import type { AdminAccount, Invitation } from '../api/types'

vi.mock('../api/auth', () => ({
  createInvitation: vi.fn(),
  listAdmins: vi.fn(),
  listInvitations: vi.fn(),
  revokeInvitation: vi.fn(),
  setAdminActive: vi.fn(),
}))

const admin: AdminAccount = {
  id: 'payroll-admin-1',
  email: 'payroll@example.test',
  role: 'payroll_admin',
  active: true,
  must_change_password: false,
  created_at: '2026-11-01T00:00:00Z',
}

const invitation: Invitation = {
  id: 'invite-1',
  email: 'new-admin@example.test',
  expires_at: '2026-12-01T00:00:00Z',
  status: 'pending',
}
const createdInvitation: Invitation = {
  id: 'invite-2',
  email: 'another-admin@example.test',
  expires_at: '2026-12-02T00:00:00Z',
  status: 'pending',
}

describe('superadmin management', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(listAdmins).mockResolvedValue([admin])
    vi.mocked(listInvitations).mockResolvedValue([invitation])
    vi.mocked(createInvitation).mockResolvedValue(createdInvitation)
    vi.mocked(revokeInvitation).mockResolvedValue()
    vi.mocked(setAdminActive).mockResolvedValue({ ...admin, active: false })
  })

  it('sends invitations, revokes pending invitations, and changes admin access', async () => {
    render(<AdminManagementPage />)
    expect(await screen.findByText('new-admin@example.test')).toBeVisible()

    fireEvent.change(screen.getByLabelText('Work email'), {
      target: { value: 'another-admin@example.test' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Send invitation' }))
    await waitFor(() =>
      expect(createInvitation).toHaveBeenCalledWith('another-admin@example.test'),
    )
    expect(await screen.findByText('Invitation sent to another-admin@example.test.')).toBeVisible()

    const existingInvitation = screen.getByRole('row', {
      name: /new-admin@example\.test/,
    })
    fireEvent.click(within(existingInvitation).getByRole('button', { name: 'Revoke' }))
    await waitFor(() => expect(revokeInvitation).toHaveBeenCalledWith(invitation.id))
    expect(await screen.findByText('revoked')).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Deactivate' }))
    await waitFor(() => expect(setAdminActive).toHaveBeenCalledWith(admin.id, false))
    expect(await screen.findByText('Deactivated')).toBeVisible()
  })
})
