import type { AccessToken } from './types'
import { SESSION_EXPIRED_EVENT } from './events'

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || '/api'
).replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

let accessToken: string | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function getAccessToken(): string | null {
  return accessToken
}

interface RequestOptions extends RequestInit {
  authenticated?: boolean
  retryAfterRefresh?: boolean
}

async function fetchResponse(
  path: string,
  options: RequestOptions,
  token: string | null,
): Promise<Response> {
  const headers = new Headers(options.headers)
  const isFormData = options.body instanceof FormData
  if (options.body && !isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (options.authenticated !== false && token) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      credentials: options.credentials ?? 'include',
    })
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') {
      throw error
    }

    throw new Error(
      'Unable to reach the payroll API. Check that the backend is running.',
    )
  }
}

async function readPayload(response: Response): Promise<unknown> {
  const contentType = response.headers.get('content-type') || ''
  if (response.status === 204) return undefined
  return contentType.includes('application/json')
    ? response.json()
    : response.text()
}

function responseError(payload: unknown, status: number): ApiError {
  const detail =
    payload && typeof payload === 'object' && 'detail' in payload
      ? payload.detail
      : null
  const message =
    typeof detail === 'string'
      ? detail
      : `The request failed with status ${status}.`
  return new ApiError(message, status)
}

async function refreshToken(): Promise<string> {
  const response = await fetchResponse(
    '/auth/refresh',
    { method: 'POST', authenticated: false, retryAfterRefresh: false },
    null,
  )
  const payload = (await readPayload(response)) as AccessToken
  if (!response.ok) throw responseError(payload, response.status)
  setAccessToken(payload.access_token)
  return payload.access_token
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const authenticated = options.authenticated !== false
  const canRefresh =
    authenticated &&
    options.retryAfterRefresh !== false &&
    accessToken !== null
  let response = await fetchResponse(path, options, accessToken)
  if (response.status === 401 && canRefresh) {
    try {
      const nextToken = await refreshToken()
      response = await fetchResponse(path, options, nextToken)
    } catch (refreshError) {
      setAccessToken(null)
      if (!(refreshError instanceof ApiError) || refreshError.status !== 401) {
        window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
        throw refreshError
      }
    }
  }
  const payload = await readPayload(response)
  if (!response.ok) {
    if (authenticated && response.status === 401) {
      setAccessToken(null)
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }
    throw responseError(payload, response.status)
  }
  return payload as T
}

export function getApiBaseUrl(): string {
  return API_BASE_URL
}
