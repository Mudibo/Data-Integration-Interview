import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Search, UserRound } from 'lucide-react'
import { getEmployeeSummary } from '../api/runs'
import type { EmployeeSummary } from '../api/types'
import { formatCurrency, formatInteger } from '../utils/format'

const summaryMetrics: Array<{
  label: string
  key: keyof Pick<
    EmployeeSummary,
    | 'total_gross_salary'
    | 'total_nssf'
    | 'total_shif'
    | 'total_housing_levy'
    | 'total_taxable_pay'
    | 'total_paye'
  >
}> = [
  { label: 'Gross salary', key: 'total_gross_salary' },
  { label: 'NSSF', key: 'total_nssf' },
  { label: 'SHIF', key: 'total_shif' },
  { label: 'Housing levy', key: 'total_housing_levy' },
  { label: 'Taxable pay', key: 'total_taxable_pay' },
  { label: 'PAYE', key: 'total_paye' },
]

export default function EmployeeLookupPage() {
  const [pin, setPin] = useState('')
  const [summary, setSummary] = useState<EmployeeSummary | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError('')
    setSummary(null)

    try {
      const result = await getEmployeeSummary(pin.trim())
      setSummary(result)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Employee lookup failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="page-content">
      <div className="page-heading page-heading--compact">
        <div>
          <p className="eyebrow">EMPLOYEE RECORDS</p>
          <h1>Employee lookup</h1>
          <p>Review monthly payroll and statutory deductions for a KRA PIN.</p>
        </div>
      </div>

      <section className="card employee-search-card">
        <form className="employee-search-form" onSubmit={handleSubmit}>
          <label htmlFor="kra-pin">KRA PIN</label>
          <div className="employee-search-form__row">
            <div className="employee-search-input">
              <UserRound size={17} aria-hidden="true" />
              <input
                autoComplete="off"
                id="kra-pin"
                maxLength={16}
                onChange={(event: ChangeEvent<HTMLInputElement>) => setPin(event.target.value)}
                placeholder="Enter employee KRA PIN"
                value={pin}
              />
            </div>
            <button
              className="button button--primary"
              type="submit"
              disabled={loading || pin.trim().length === 0}
            >
              <Search size={16} />
              Search employee
            </button>
          </div>
          <p className="form-hint">
            The PIN is sent to the payroll API for validation and lookup.
          </p>
        </form>
      </section>

      {loading && (
        <div className="page-loading page-loading--inline" role="status">
          <span className="spinner" />
          Looking up employee…
        </div>
      )}

      {error && (
        <div className="inline-error employee-error" role="alert">
          {error}
        </div>
      )}

      {summary && (
        <section className="employee-result" aria-live="polite">
          <div className="card employee-result__header">
            <div className="employee-avatar">
              <UserRound size={22} />
            </div>
            <div>
              <p className="eyebrow">EMPLOYEE PAYROLL SUMMARY</p>
              <h2>{summary.kra_pin}</h2>
              <p>{formatInteger(summary.record_count)} monthly records found</p>
            </div>
          </div>

          <div className="employee-metrics">
            {summaryMetrics.map(({ label, key }) => (
              <article className="card employee-metric" key={key}>
                <span>{label}</span>
                <strong>{formatCurrency(summary[key])}</strong>
              </article>
            ))}
          </div>

          <section className="card employee-records-card">
            <div className="card-heading">
              <div>
                <h2>Monthly records</h2>
                <p>Payroll amounts and calculated deductions</p>
              </div>
            </div>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">PERIOD</th>
                    <th scope="col">GROSS SALARY</th>
                    <th scope="col">TAXABLE PAY</th>
                    <th scope="col">NSSF</th>
                    <th scope="col">SHIF</th>
                    <th scope="col">PAYE</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.records.map((record) => (
                    <tr key={`${record.employee_id}-${record.period}`}>
                      <td>{record.period}</td>
                      <td>{formatCurrency(record.gross_salary)}</td>
                      <td>{formatCurrency(record.taxable_pay)}</td>
                      <td>{formatCurrency(record.nssf)}</td>
                      <td>{formatCurrency(record.shif)}</td>
                      <td>{formatCurrency(record.paye)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </section>
      )}
    </main>
  )
}
