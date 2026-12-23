import { useEffect, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, ShieldCheck } from 'lucide-react'
import {
  acceptInvitation,
  changePassword,
  confirmPasswordReset,
  requestPasswordReset,
  resendLoginOtp,
} from '../api/auth'
import type { OtpChallenge } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { navigate } from '../routing/navigation'

interface PageNotice {
  message: string
  tone?: 'success' | 'error'
}

function PasswordFields({
  password,
  setPassword,
  confirmPassword,
  setConfirmPassword,
}: {
  password: string
  setPassword: (value: string) => void
  confirmPassword: string
  setConfirmPassword: (value: string) => void
}) {
  return (
    <>
      <label className="form-field">
        <span>Password</span>
        <input
          autoComplete="new-password"
          minLength={12}
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
      </label>
      <label className="form-field">
        <span>Confirm password</span>
        <input
          autoComplete="new-password"
          minLength={12}
          onChange={(event) => setConfirmPassword(event.target.value)}
          required
          type="password"
          value={confirmPassword}
        />
      </label>
    </>
  )
}

export function LandingPage() {
  return (
    <main className="public-landing">
      <div className="public-landing__brand">
        <span className="brand-mark" aria-hidden="true">e</span>
        <span><strong>ETAXFILER</strong><small>PAYROLL OPERATIONS</small></span>
      </div>
      <section className="public-landing__content">
        <p className="eyebrow">PAYROLL OPERATIONS PLATFORM</p>
        <h1>Reliable payroll processing, with an audit trail you can trust.</h1>
        <p className="public-landing__intro">
          Explore the read-only synthetic demo or sign in to the protected
          administrator workspace.
        </p>
        <div className="public-landing__choices">
          <button
            className="public-choice public-choice--demo"
            onClick={() => navigate('/demo')}
            type="button"
          >
            <span><strong>Explore demo</strong><small>Public · synthetic data · read only</small></span>
            <ArrowRight aria-hidden="true" />
          </button>
          <button
            className="public-choice"
            onClick={() => navigate('/login')}
            type="button"
          >
            <span><strong>Admin sign in</strong><small>Email and password with email OTP</small></span>
            <ArrowRight aria-hidden="true" />
          </button>
        </div>
        <p className="public-landing__security">
          <ShieldCheck size={17} aria-hidden="true" />
          Protected payroll workflows require an authenticated administrator.
        </p>
      </section>
    </main>
  )
}

export function LoginPage({ initialNotice = '' }: { initialNotice?: string }) {
  const { beginLogin, verifyOtp } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null)
  const [otp, setOtp] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [notice, setNotice] = useState<PageNotice | null>(
    initialNotice ? { message: initialNotice, tone: 'success' } : null,
  )
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setTimeout(() => setCooldown((value) => value - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  async function handleCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setNotice(null)
    try {
      const nextChallenge = await beginLogin(email.trim(), password)
      setChallenge(nextChallenge)
      setOtp('')
      setCooldown(60)
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'Could not sign in.',
        tone: 'error',
      })
    } finally {
      setBusy(false)
    }
  }

  async function handleVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!challenge) return
    setBusy(true)
    setNotice(null)
    try {
      const signedInUser = await verifyOtp(challenge.challenge_id, otp.trim())
      navigate(
        signedInUser.must_change_password ? '/change-password' : '/admin',
        true,
      )
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'OTP verification failed.',
        tone: 'error',
      })
    } finally {
      setBusy(false)
    }
  }

  async function handleResend() {
    if (!challenge || cooldown > 0) return
    setBusy(true)
    setNotice(null)
    try {
      const resent = await resendLoginOtp(challenge.challenge_id)
      setChallenge(resent)
      setOtp('')
      setCooldown(60)
      setNotice({ message: 'A new verification code was sent.' })
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'Could not resend the code.',
        tone: 'error',
      })
      if (error instanceof Error && error.message.includes('cooldown')) {
        setCooldown(60)
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card" aria-labelledby="auth-title">
        <button className="text-link auth-back" onClick={() => navigate('/')} type="button">
          <ArrowLeft size={16} /> Back to choices
        </button>
        <p className="eyebrow">ADMINISTRATOR ACCESS</p>
        <h1 id="auth-title">{challenge ? 'Verify your email' : 'Admin sign in'}</h1>
        <p className="auth-card__intro">
          {challenge
            ? `Enter the six-digit code sent to ${challenge.masked_destination}.`
            : 'Sign in with your administrator credentials. We will email a one-time verification code.'}
        </p>
        {notice && (
          <div className={notice.tone === 'error' ? 'inline-error' : 'auth-notice'} role={notice.tone === 'error' ? 'alert' : 'status'}>
            {notice.message}
          </div>
        )}
        {!challenge ? (
          <form className="auth-form" onSubmit={handleCredentials}>
            <label className="form-field">
              <span>Email</span>
              <input
                autoComplete="username"
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </label>
            <label className="form-field">
              <span>Password</span>
              <input
                autoComplete="current-password"
                onChange={(event) => setPassword(event.target.value)}
                required
                type="password"
                value={password}
              />
            </label>
            <button className="button button--primary auth-submit" disabled={busy} type="submit">
              {busy ? 'Sending code…' : 'Continue'}
            </button>
            <button className="text-link" onClick={() => navigate('/forgot-password')} type="button">
              Forgot your password?
            </button>
          </form>
        ) : (
          <form className="auth-form" onSubmit={handleVerify}>
            <label className="form-field">
              <span>One-time code</span>
              <input
                autoComplete="one-time-code"
                inputMode="numeric"
                maxLength={10}
                onChange={(event) => setOtp(event.target.value.replace(/\D/g, ''))}
                required
                value={otp}
              />
            </label>
            <button className="button button--primary auth-submit" disabled={busy || otp.length < 6} type="submit">
              {busy ? 'Verifying…' : 'Verify and sign in'}
            </button>
            <div className="auth-form__secondary-actions">
              <button className="text-link" disabled={busy || cooldown > 0} onClick={handleResend} type="button">
                {cooldown > 0 ? `Resend code in ${cooldown}s` : 'Resend code'}
              </button>
              <button className="text-link" disabled={busy} onClick={() => setChallenge(null)} type="button">
                Use another account
              </button>
            </div>
          </form>
        )}
      </section>
    </main>
  )
}

export function InvitationAcceptancePage() {
  const token = new URLSearchParams(window.location.search).get('token') || ''
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [notice, setNotice] = useState<PageNotice | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password !== confirmPassword) {
      setNotice({ message: 'Passwords do not match.', tone: 'error' })
      return
    }
    setBusy(true)
    setNotice(null)
    try {
      await acceptInvitation(token, password)
      navigate('/login?registered=1', true)
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'Could not accept invitation.',
        tone: 'error',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <CredentialForm
      title="Accept administrator invitation"
      intro="Set a password of at least 12 characters to activate your payroll-admin account."
      tokenAvailable={Boolean(token)}
      notice={notice}
      busy={busy}
      password={password}
      setPassword={setPassword}
      confirmPassword={confirmPassword}
      setConfirmPassword={setConfirmPassword}
      onSubmit={handleSubmit}
      submitLabel="Create account"
    />
  )
}

export function PasswordResetRequestPage() {
  const [email, setEmail] = useState('')
  const [notice, setNotice] = useState<PageNotice | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setNotice(null)
    try {
      const response = await requestPasswordReset(email.trim())
      setNotice({ message: response.message })
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'Could not request a reset.',
        tone: 'error',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <button className="text-link auth-back" onClick={() => navigate('/login')} type="button">
          <ArrowLeft size={16} /> Back to sign in
        </button>
        <p className="eyebrow">ACCOUNT RECOVERY</p>
        <h1>Reset your password</h1>
        <p className="auth-card__intro">Enter your administrator email. If the account exists, reset instructions will be sent.</p>
        {notice && <div className={notice.tone === 'error' ? 'inline-error' : 'auth-notice'} role={notice.tone === 'error' ? 'alert' : 'status'}>{notice.message}</div>}
        <form className="auth-form" onSubmit={handleSubmit}>
          <label className="form-field"><span>Email</span><input autoComplete="email" onChange={(event) => setEmail(event.target.value)} required type="email" value={email} /></label>
          <button className="button button--primary auth-submit" disabled={busy} type="submit">{busy ? 'Sending…' : 'Send reset instructions'}</button>
        </form>
      </section>
    </main>
  )
}

export function PasswordResetConfirmationPage() {
  const token = new URLSearchParams(window.location.search).get('token') || ''
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [notice, setNotice] = useState<PageNotice | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password !== confirmPassword) {
      setNotice({ message: 'Passwords do not match.', tone: 'error' })
      return
    }
    setBusy(true)
    setNotice(null)
    try {
      await confirmPasswordReset(token, password)
      navigate('/login?passwordChanged=1', true)
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'Could not reset password.',
        tone: 'error',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <CredentialForm
      title="Choose a new password"
      intro="Use at least 12 characters. Reset links can only be used once."
      tokenAvailable={Boolean(token)}
      notice={notice}
      busy={busy}
      password={password}
      setPassword={setPassword}
      confirmPassword={confirmPassword}
      setConfirmPassword={setConfirmPassword}
      onSubmit={handleSubmit}
      submitLabel="Save new password"
    />
  )
}

function CredentialForm({
  title,
  intro,
  tokenAvailable,
  notice,
  busy,
  password,
  setPassword,
  confirmPassword,
  setConfirmPassword,
  onSubmit,
  submitLabel,
}: {
  title: string
  intro: string
  tokenAvailable: boolean
  notice: PageNotice | null
  busy: boolean
  password: string
  setPassword: (value: string) => void
  confirmPassword: string
  setConfirmPassword: (value: string) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  submitLabel: string
}) {
  return (
    <main className="auth-shell">
      <section className="auth-card">
        <button className="text-link auth-back" onClick={() => navigate('/login')} type="button">
          <ArrowLeft size={16} /> Back to sign in
        </button>
        <p className="eyebrow">SECURE ACCOUNT SETUP</p>
        <h1>{title}</h1>
        <p className="auth-card__intro">{intro}</p>
        {!tokenAvailable && <div className="inline-error" role="alert">This link is missing its token. Request a new link or invitation.</div>}
        {notice && <div className={notice.tone === 'error' ? 'inline-error' : 'auth-notice'} role={notice.tone === 'error' ? 'alert' : 'status'}>{notice.message}</div>}
        {tokenAvailable && (
          <form className="auth-form" onSubmit={onSubmit}>
            <PasswordFields password={password} setPassword={setPassword} confirmPassword={confirmPassword} setConfirmPassword={setConfirmPassword} />
            <button className="button button--primary auth-submit" disabled={busy} type="submit">{busy ? 'Saving…' : submitLabel}</button>
          </form>
        )}
      </section>
    </main>
  )
}

export function ForcedPasswordChangePage() {
  const { user, clearSession } = useAuth()
  const [currentPassword, setCurrentPassword] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [notice, setNotice] = useState<PageNotice | null>(null)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password !== confirmPassword) {
      setNotice({ message: 'Passwords do not match.', tone: 'error' })
      return
    }
    setBusy(true)
    setNotice(null)
    try {
      await changePassword(user?.must_change_password ? null : currentPassword, password)
      clearSession()
      navigate('/login?passwordChanged=1', true)
    } catch (error) {
      setNotice({
        message: error instanceof Error ? error.message : 'Could not change password.',
        tone: 'error',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <p className="eyebrow">SECURE YOUR ACCOUNT</p>
        <h1>Change your password</h1>
        <p className="auth-card__intro">Your administrator account must use a new password before you can continue.</p>
        {notice && <div className="inline-error" role="alert">{notice.message}</div>}
        <form className="auth-form" onSubmit={handleSubmit}>
          {!user?.must_change_password && (
            <label className="form-field"><span>Current password</span><input autoComplete="current-password" onChange={(event) => setCurrentPassword(event.target.value)} required type="password" value={currentPassword} /></label>
          )}
          <PasswordFields password={password} setPassword={setPassword} confirmPassword={confirmPassword} setConfirmPassword={setConfirmPassword} />
          <button className="button button--primary auth-submit" disabled={busy} type="submit">{busy ? 'Updating…' : 'Change password'}</button>
        </form>
      </section>
    </main>
  )
}
