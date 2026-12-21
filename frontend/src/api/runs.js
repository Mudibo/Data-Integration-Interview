import { apiRequest } from './client'

export function listRuns({ limit = 20, offset = 0 } = {}) {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return apiRequest(`/runs?${query}`)
}

export function getRun(runId) {
  return apiRequest(`/runs/${encodeURIComponent(runId)}`)
}

export function getRunExceptions(runId) {
  return apiRequest(`/runs/${encodeURIComponent(runId)}/exceptions`)
}

export function uploadPayrollFile(file) {
  const formData = new FormData()
  formData.append('file', file)

  return apiRequest('/runs', {
    method: 'POST',
    body: formData,
  })
}

export function retryRunSubmission(runId) {
  return apiRequest(`/runs/${encodeURIComponent(runId)}/retry-submission`, {
    method: 'POST',
  })
}

export function getEmployeeSummary(pin) {
  return apiRequest(`/employees/${encodeURIComponent(pin)}/summary`)
}
