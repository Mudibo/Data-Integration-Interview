import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { MailPlus, RefreshCw, ShieldCheck, UserRoundCheck, UserRoundX } from 'lucide-react'
import {
  createInvitation,
  listAdmins,
  listInvitations,
  revokeInvitation,
  setAdminActive,
} from '../api/auth'
import type { AdminAccount, Invitation } from '../api/types'
import { formatDate } from '../utils/format'

export default function AdminManagementPage() {
  const [admins, setAdmins] = useState<AdminAccount[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const refresh = useCallback(async () => {
    try {
      const [nextAdmins, nextInvitations] = await Promise.all([
        listAdmins(),
        listInvitations(),
      ])
      setAdmins(nextAdmins)
      setInvitations(nextInvitations)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not load administrator accounts.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  async function handleInvite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusyId('invite')
    setError('')
    setNotice('')
    try {
      const invitation = await createInvitation(email.trim())
      setInvitations((current) => [invitation, ...current])
      setEmail('')
      setNotice(`Invitation sent to ${invitation.email}.`)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not send invitation.')
    } finally {
      setBusyId('')
    }
  }

  async function handleRevoke(invitation: Invitation) {
    setBusyId(invitation.id)
    setError('')
    setNotice('')
    try {
      await revokeInvitation(invitation.id)
      setInvitations((current) =>
        current.map((item) =>
          item.id === invitation.id ? { ...item, status: 'revoked' } : item,
        ),
      )
      setNotice(`Invitation for ${invitation.email} was revoked.`)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not revoke invitation.')
    } finally {
      setBusyId('')
    }
  }

  async function handleStatusChange(admin: AdminAccount) {
    setBusyId(admin.id)
    setError('')
    setNotice('')
    try {
      const updated = await setAdminActive(admin.id, !admin.active)
      setAdmins((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      )
      setNotice(`${updated.email} is now ${updated.active ? 'active' : 'deactivated'}.`)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not update administrator.')
    } finally {
      setBusyId('')
    }
  }

  return (
    <main className="page-content">
      <div className="page-heading page-heading--compact">
        <div>
          <p className="eyebrow">SUPERADMIN CONTROLS</p>
          <h1>Administrator access</h1>
          <p>Invite payroll administrators and manage their active access.</p>
        </div>
        <button className="button button--secondary" disabled={loading} onClick={() => { setLoading(true); setError(''); void refresh() }} type="button">
          <RefreshCw size={16} /> Refresh
        </button>
      </div>

      {error && <div className="inline-error" role="alert">{error}</div>}
      {notice && <div className="auth-notice" role="status">{notice}</div>}

      <section className="card admin-invite-card">
        <div className="card-heading">
          <div><h2>Invite an administrator</h2><p>Invitation links are sent by email and expire after seven days.</p></div>
          <MailPlus size={22} aria-hidden="true" />
        </div>
        <form className="employee-search-form" onSubmit={handleInvite}>
          <label htmlFor="admin-invite-email">Work email</label>
          <div className="employee-search-form__row">
            <input id="admin-invite-email" onChange={(event) => setEmail(event.target.value)} required type="email" value={email} />
            <button className="button button--primary" disabled={busyId === 'invite'} type="submit">
              {busyId === 'invite' ? 'Sending…' : 'Send invitation'}
            </button>
          </div>
        </form>
      </section>

      <section className="card admin-list-card">
        <div className="card-heading"><div><h2>Pending invitations</h2><p>Revoke invitations that have not been accepted.</p></div></div>
        {loading ? <div className="table-state" role="status"><span className="spinner" />Loading invitations…</div> : invitations.length === 0 ? <p className="empty-state">There are no outstanding invitations.</p> : (
          <div className="table-scroll"><table className="data-table">
            <thead><tr><th>Email</th><th>Status</th><th>Expires</th><th>Action</th></tr></thead>
            <tbody>{invitations.map((invitation) => (
              <tr key={invitation.id}>
                <td>{invitation.email}</td><td>{invitation.status}</td><td>{formatDate(invitation.expires_at)}</td>
                <td><button className="button button--secondary button--small" disabled={invitation.status !== 'pending' || busyId === invitation.id} onClick={() => void handleRevoke(invitation)} type="button">Revoke</button></td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </section>

      <section className="card admin-list-card">
        <div className="card-heading"><div><h2>Payroll administrators</h2><p>Deactivated users immediately lose access to protected API requests.</p></div></div>
        {loading ? <div className="table-state" role="status"><span className="spinner" />Loading administrators…</div> : (
          <div className="table-scroll"><table className="data-table">
            <thead><tr><th>Email</th><th>Role</th><th>Access</th><th>Created</th><th>Action</th></tr></thead>
            <tbody>{admins.map((admin) => (
              <tr key={admin.id}>
                <td>{admin.email}</td><td>{admin.role === 'superadmin' ? <span className="admin-role"><ShieldCheck size={15} /> Superadmin</span> : 'Payroll admin'}</td>
                <td>{admin.active ? 'Active' : 'Deactivated'}</td><td>{formatDate(admin.created_at)}</td>
                <td>{admin.role === 'payroll_admin' ? (
                  <button className="button button--secondary button--small" disabled={busyId === admin.id} onClick={() => void handleStatusChange(admin)} type="button">
                    {admin.active ? <UserRoundX size={15} /> : <UserRoundCheck size={15} />}
                    {admin.active ? 'Deactivate' : 'Reactivate'}
                  </button>
                ) : <span className="admin-role"><ShieldCheck size={15} /> Protected</span>}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </section>
    </main>
  )
}
