import { apiRequest } from './client'
import type {
  CorrectionResponse,
  DraftRowInput,
  EmployeeSummary,
  PaginatedRuns,
  Run,
  RunException,
} from './types'

export interface RunFilters {
  limit?: number
  offset?: number
  search?: string
  status?: string
}

export function listRuns({
  limit = 20,
  offset = 0,
  search = '',
  status = '',
}: RunFilters = {}): Promise<PaginatedRuns> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (search.trim()) query.set('search', search.trim())
  if (status) query.set('status', status)
  return apiRequest(`/runs?${query}`)
}

export function getRun(runId: string): Promise<Run> {
  return apiRequest(`/runs/${encodeURIComponent(runId)}`)
}

export function getRunExceptions(runId: string): Promise<RunException[]> {
  return apiRequest(`/runs/${encodeURIComponent(runId)}/exceptions`)
}

export function createDraft(file: File): Promise<Run> {
  const formData = new FormData()
  formData.append('file', file)
  return apiRequest('/runs/drafts', {
    method: 'POST',
    body: formData,
  })
}

export function updateDraft(runId: string, rows: DraftRowInput[]): Promise<Run> {
  return apiRequest(`/runs/${encodeURIComponent(runId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ rows }),
  })
}

export function processDraft(runId: string): Promise<Run> {
  return apiRequest(`/runs/${encodeURIComponent(runId)}/process`, {
    method: 'POST',
  })
}

export function deleteDraft(runId: string): Promise<void> {
  return apiRequest(`/runs/${encodeURIComponent(runId)}`, {
    method: 'DELETE',
  })
}

export function createCorrection(
  runId: string,
  file: File,
  reason: string,
): Promise<CorrectionResponse> {
  const formData = new FormData()
  formData.append('reason', reason)
  formData.append('file', file)
  return apiRequest(`/runs/${encodeURIComponent(runId)}/corrections`, {
    method: 'POST',
    body: formData,
  })
}

export function uploadPayrollFile(file: File): Promise<Run> {
  const formData = new FormData()
  formData.append('file', file)
  return apiRequest('/runs', {
    method: 'POST',
    body: formData,
  })
}

export function retryRunSubmission(runId: string): Promise<Run> {
  return apiRequest(`/runs/${encodeURIComponent(runId)}/retry-submission`, {
    method: 'POST',
  })
}

export function getEmployeeSummary(pin: string): Promise<EmployeeSummary> {
  return apiRequest(`/employees/${encodeURIComponent(pin)}/summary`)
}
