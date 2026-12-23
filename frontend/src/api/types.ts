export type UserRole = 'superadmin' | 'payroll_admin'

export type RunStatus =
  | 'draft'
  | 'processing'
  | 'completed'
  | 'partial_submission'
  | 'failed'
  | 'correction_pending'

export interface CurrentUser {
  id: string
  email: string
  role: UserRole
  active: boolean
  must_change_password: boolean
}

export interface OtpChallenge {
  challenge_id: string
  masked_destination: string
  expires_in_seconds: number
}

export interface AccessToken {
  access_token: string
  token_type: 'bearer'
  expires_in: number
}

export interface AdminAccount extends CurrentUser {
  created_at: string
}

export interface Invitation {
  id: string
  email: string
  expires_at: string
  status: 'pending' | 'expired' | 'revoked'
}

export interface GatewayBatch {
  id: number
  run_id: string
  batch_index: number
  idempotency_key: string
  status: 'pending' | 'submitted' | 'failed'
  http_status: number | null
  attempts: number
  receipt: string | null
  replayed: boolean
  accepted_count: number
  rejected_count: number
  error_message: string | null
  created_at: string
  updated_at: string
}

export interface DraftRow {
  id: string
  row_order: number
  row_data: Record<string, string>
  validation_errors: string[]
}

export interface DraftRowInput {
  row_id?: string
  data: Record<string, string>
}

export interface RunSummary {
  id: string
  filename: string
  status: RunStatus
  rows_read: number
  rows_loaded: number
  rows_rejected: number
  duplicates_dropped: number
  conflicts: number
  created_at: string
  completed_at: string | null
}

export interface Run extends RunSummary {
  file_hash: string
  gateway_batches: GatewayBatch[]
  deleted_at: string | null
  draft_rows: DraftRow[]
}

export interface PaginatedRuns {
  items: RunSummary[]
  total: number
  limit: number
  offset: number
}

export interface RunException {
  id: number
  run_id: string
  line_number: number
  exception_type: 'rejected' | 'duplicate' | 'conflict'
  kra_pin: string | null
  period: string | null
  gross_salary: string | null
  reason: string
  raw_row: Record<string, unknown>
  created_at: string
}

export interface PayrollRecord {
  employee_id: string
  full_name: string
  period: string
  gross_salary: string
  nssf: string
  shif: string
  housing_levy: string
  taxable_pay: string
  tax_before_relief: string
  personal_relief: string
  paye: string
}

export interface EmployeeSummary {
  kra_pin: string
  record_count: number
  total_gross_salary: string
  total_nssf: string
  total_shif: string
  total_housing_levy: string
  total_taxable_pay: string
  total_tax_before_relief: string
  total_personal_relief: string
  total_paye: string
  records: PayrollRecord[]
}

export interface CorrectionResponse {
  correction_id: number
  run_id: string
  original_run_id: string
  status: 'correction_pending'
  reason: string
  created_at: string
  rows_read: number
  rows_loaded: number
  rows_rejected: number
  records: PayrollRecord[]
}

export interface DemoOverview {
  total_runs: number
  completed_runs: number
  partial_submission_runs: number
  failed_runs: number
  rows_read: number
  rows_loaded: number
  rows_rejected: number
  processing_volume: Array<{
    date: string
    runs: number
    rows_loaded: number
  }>
}

export type DemoRunStatus = 'completed' | 'partial_submission' | 'failed'

export interface DemoRunSummary extends RunSummary {
  status: DemoRunStatus
}

export interface DemoRunDetail extends DemoRunSummary {
  validation_examples: string[]
  gateway_receipts: Array<{
    batch_index: number
    status: 'pending' | 'submitted' | 'failed'
    accepted_count: number
    rejected_count: number
    receipt: string | null
  }>
}
