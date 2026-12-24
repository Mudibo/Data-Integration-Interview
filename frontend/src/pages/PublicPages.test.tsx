import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LoginPage } from './PublicPages'
import { LandingPage } from './LandingPage'

const authMocks = vi.hoisted(() => ({
  beginLogin: vi.fn(),
  verifyOtp: vi.fn(),
}))

vi.mock('../auth/AuthProvider', () => ({
  useAuth: () => ({
    user: null,
    loading: false,
    restoreError: '',
    beginLogin: authMocks.beginLogin,
    verifyOtp: authMocks.verifyOtp,
    signOut: vi.fn(),
    clearSession: vi.fn(),
  }),
}))

vi.mock('../api/auth', () => ({
  acceptInvitation: vi.fn(),
  changePassword: vi.fn(),
  confirmPasswordReset: vi.fn(),
  requestPasswordReset: vi.fn(),
  resendLoginOtp: vi.fn(),
}))

describe('administrator login', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.history.replaceState(null, '', '/login')
    authMocks.beginLogin.mockResolvedValue({
      challenge_id: 'challenge-1',
      masked_destination: 'a***@example.test',
      expires_in_seconds: 300,
    })
    authMocks.verifyOtp.mockResolvedValue({
      id: 'admin-1',
      email: 'admin@example.test',
      role: 'payroll_admin',
      active: true,
      must_change_password: false,
    })
  })

  it('requires the email OTP before entering the protected workspace', async () => {
    render(<LoginPage />)
    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'admin@example.test' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'correct-horse-battery-staple' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }))

    expect(await screen.findByRole('heading', { name: 'Verify your email' })).toBeVisible()
    expect(authMocks.beginLogin).toHaveBeenCalledWith(
      'admin@example.test',
      'correct-horse-battery-staple',
    )
    expect(screen.getByRole('button', { name: 'Resend code in 60s' })).toBeDisabled()

    const otp = screen.getByLabelText('One-time code')
    fireEvent.change(otp, { target: { value: '12a345' } })
    expect(otp).toHaveValue('12345')
    expect(screen.getByRole('button', { name: 'Verify and sign in' })).toBeDisabled()
    fireEvent.change(otp, { target: { value: '123456' } })
    fireEvent.click(screen.getByRole('button', { name: 'Verify and sign in' }))

    await waitFor(() =>
      expect(authMocks.verifyOtp).toHaveBeenCalledWith('challenge-1', '123456'),
    )
    expect(window.location.pathname).toBe('/admin')
  })
})

describe('landing page', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/')
  })

  it('shows the hero, both paths and the demo numbers', () => {
    render(<LandingPage docsUrl="https://docs.example.test" />)
    expect(
      screen.getByRole('heading', { level: 1, name: /Payroll you can check/ }),
    ).toBeVisible()
    expect(screen.getByRole('heading', { name: 'I want to explore' })).toBeVisible()
    expect(screen.getByRole('heading', { name: 'I run payroll' })).toBeVisible()
    expect(screen.getByText('Numbers you can explore, all synthetic.')).toBeVisible()
    for (const link of screen.getAllByRole('link', { name: 'Help & API docs' })) {
      expect(link).toHaveAttribute('href', 'https://docs.example.test')
    }
  })

  it('switches the product preview between workflow steps', () => {
    render(<LandingPage docsUrl="" />)
    expect(screen.getByText('Missing tax code')).toBeVisible()

    fireEvent.click(screen.getByRole('tab', { name: /Upload/ }))
    expect(screen.getByText('File checked')).toBeVisible()
    expect(screen.queryByText('Missing tax code')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: /Submit/ }))
    expect(screen.getByText('183 rows ready')).toBeVisible()
  })

  it('routes the demo and admin calls to action inside the app', () => {
    render(<LandingPage docsUrl="" />)
    fireEvent.click(screen.getByRole('link', { name: /Explore the live demo/ }))
    expect(window.location.pathname).toBe('/demo')

    window.history.replaceState(null, '', '/')
    render(<LandingPage docsUrl="" />)
    fireEvent.click(screen.getAllByRole('link', { name: /Admin sign in/ })[0])
    expect(window.location.pathname).toBe('/login')
  })
})
