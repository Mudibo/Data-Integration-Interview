import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  apiRequest,
  getAccessToken,
  setAccessToken,
} from './client'
import { SESSION_EXPIRED_EVENT } from './events'
import { getDemoOverview } from './demo'

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('authenticated API client', () => {
  beforeEach(() => {
    setAccessToken(null)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setAccessToken(null)
  })

  it('refreshes once after a 401 and retries with the new bearer token', async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      .mockResolvedValueOnce(jsonResponse({ access_token: 'fresh-token' }))
      .mockResolvedValueOnce(jsonResponse({ ok: true }))
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken('old-token')

    await expect(
      apiRequest<{ ok: boolean }>('/auth/invitations'),
    ).resolves.toEqual({ ok: true })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(new Headers(fetchMock.mock.calls[0][1]?.headers).get('Authorization')).toBe(
      'Bearer old-token',
    )
    expect(new Headers(fetchMock.mock.calls[2][1]?.headers).get('Authorization')).toBe(
      'Bearer fresh-token',
    )
    expect(getAccessToken()).toBe('fresh-token')
  })

  it('clears the access token and signals when refresh is rejected', async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ detail: 'expired' }, 401))
      .mockResolvedValueOnce(jsonResponse({ detail: 'refresh expired' }, 401))
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken('old-token')
    const onExpired = vi.fn()
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired)

    try {
      await expect(apiRequest('/runs')).rejects.toMatchObject({ status: 401 })
      expect(getAccessToken()).toBeNull()
      expect(onExpired).toHaveBeenCalledOnce()
    } finally {
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired)
    }
  })

  it('omits browser cookies from public demo requests', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse({
        total_runs: 0,
        completed_runs: 0,
        partial_submission_runs: 0,
        failed_runs: 0,
        rows_read: 0,
        rows_loaded: 0,
        rows_rejected: 0,
        processing_volume: [],
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await getDemoOverview()

    expect(fetchMock.mock.calls[0][1]?.credentials).toBe('omit')
  })
})
