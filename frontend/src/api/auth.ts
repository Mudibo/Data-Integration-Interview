import { apiRequest, setAccessToken } from './client'
import type {
  AccessToken,
  AdminAccount,
  CurrentUser,
  Invitation,
  OtpChallenge,
} from './types'

export async function startLogin(
  email: string,
  password: string,
): Promise<OtpChallenge> {
  return apiRequest<OtpChallenge>('/auth/login', {
    method: 'POST',
    authenticated: false,
    body: JSON.stringify({ email, password }),
  })
}

export async function verifyLoginOtp(
  challengeId: string,
  otp: string,
): Promise<AccessToken> {
  const token = await apiRequest<AccessToken>('/auth/login/otp/verify', {
    method: 'POST',
    authenticated: false,
    body: JSON.stringify({ challenge_id: challengeId, otp }),
  })
  setAccessToken(token.access_token)
  return token
}

export function resendLoginOtp(challengeId: string): Promise<OtpChallenge> {
  return apiRequest<OtpChallenge>('/auth/login/otp/resend', {
    method: 'POST',
    authenticated: false,
    body: JSON.stringify({ challenge_id: challengeId }),
  })
}

export async function restoreSession(): Promise<CurrentUser> {
  const token = await apiRequest<AccessToken>('/auth/refresh', {
    method: 'POST',
    authenticated: false,
    retryAfterRefresh: false,
  })
  setAccessToken(token.access_token)
  return currentUser()
}

export function currentUser(): Promise<CurrentUser> {
  return apiRequest<CurrentUser>('/auth/me')
}

export async function logout(): Promise<void> {
  try {
    await apiRequest<void>('/auth/logout', { method: 'POST' })
  } finally {
    setAccessToken(null)
  }
}

export function acceptInvitation(token: string, password: string): Promise<AdminAccount> {
  return apiRequest<AdminAccount>('/auth/register', {
    method: 'POST',
    authenticated: false,
    body: JSON.stringify({ token, password }),
  })
}

export function listInvitations(): Promise<Invitation[]> {
  return apiRequest<Invitation[]>('/auth/invitations')
}

export function createInvitation(email: string): Promise<Invitation> {
  return apiRequest<Invitation>('/auth/invitations', {
    method: 'POST',
    body: JSON.stringify({ email }),
  })
}

export function revokeInvitation(id: string): Promise<void> {
  return apiRequest(`/auth/invitations/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  })
}

export function listAdmins(): Promise<AdminAccount[]> {
  return apiRequest('/auth/admins')
}

export function setAdminActive(id: string, active: boolean): Promise<AdminAccount> {
  return apiRequest<AdminAccount>(`/auth/admins/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ active }),
  })
}

export function requestPasswordReset(email: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>('/auth/password-reset/request', {
    method: 'POST',
    authenticated: false,
    body: JSON.stringify({ email }),
  })
}

export function confirmPasswordReset(
  token: string,
  newPassword: string,
): Promise<void> {
  return apiRequest('/auth/password-reset/confirm', {
    method: 'POST',
    authenticated: false,
    body: JSON.stringify({ token, new_password: newPassword }),
  })
}

export function changePassword(
  currentPassword: string | null,
  newPassword: string,
): Promise<CurrentUser> {
  return apiRequest<CurrentUser>('/auth/password/change', {
    method: 'POST',
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  })
}
