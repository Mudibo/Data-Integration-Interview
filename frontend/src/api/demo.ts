import { apiRequest } from './client'
import type {
  DemoOverview,
  DemoRunDetail,
  DemoRunStatus,
  DemoRunSummary,
} from './types'

export interface DemoRunPage {
  items: DemoRunSummary[]
  total: number
  limit: number
  offset: number
}

export function getDemoOverview(): Promise<DemoOverview> {
  return apiRequest<DemoOverview>('/demo/overview', {
    authenticated: false,
    credentials: 'omit',
  })
}

export function listDemoRuns({
  limit = 20,
  offset = 0,
  search = '',
  status,
}: {
  limit?: number
  offset?: number
  search?: string
  status?: DemoRunStatus | ''
} = {}): Promise<DemoRunPage> {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (search.trim()) query.set('search', search.trim())
  if (status) query.set('status', status)
  return apiRequest<DemoRunPage>(`/demo/runs?${query}`, {
    authenticated: false,
    credentials: 'omit',
  })
}

export function getDemoRun(runId: string): Promise<DemoRunDetail> {
  return apiRequest<DemoRunDetail>(`/demo/runs/${encodeURIComponent(runId)}`, {
    authenticated: false,
    credentials: 'omit',
  })
}

export function getDemoSampleReport(format: 'markdown' | 'html' = 'markdown'): Promise<string> {
  return apiRequest<string>(`/demo/reports/sample?format=${format}`, {
    authenticated: false,
    credentials: 'omit',
  })
}
