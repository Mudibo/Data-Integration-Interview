import {
  startTransition,
  useEffect,
  useOptimistic,
  useReducer,
  useState,
} from 'react'
import { Plus, Redo2, Save, Trash2, Undo2 } from 'lucide-react'
import { updateDraft } from '../api/runs'
import type { DraftRow, DraftRowInput, Run } from '../api/types'

const ROW_FIELDS = [
  { key: 'employee_id', label: 'Employee ID' },
  { key: 'full_name', label: 'Name' },
  { key: 'kra_pin', label: 'KRA PIN' },
  { key: 'period', label: 'Period' },
  { key: 'gross_salary', label: 'Gross salary' },
] as const

interface EditableRow {
  row_id: string
  data: Record<string, string>
  validation_errors: string[]
}

interface HistoryState {
  past: EditableRow[][]
  present: EditableRow[]
  future: EditableRow[][]
}

type HistoryAction =
  | { type: 'commit'; rows: EditableRow[] }
  | { type: 'undo'; rows: EditableRow[] }
  | { type: 'redo'; rows: EditableRow[] }

function fromServer(rows: DraftRow[]): EditableRow[] {
  return rows.map((row) => ({
    row_id: row.id,
    data: { ...row.row_data },
    validation_errors: row.validation_errors,
  }))
}

function historyReducer(state: HistoryState, action: HistoryAction): HistoryState {
  if (action.type === 'commit') {
    return {
      past: [...state.past, state.present].slice(-20),
      present: action.rows,
      future: [],
    }
  }
  if (action.type === 'undo' && state.past.length > 0) {
    return {
      past: state.past.slice(0, -1),
      present: action.rows,
      future: [state.present, ...state.future].slice(0, 20),
    }
  }
  if (action.type === 'redo' && state.future.length > 0) {
    return {
      past: [...state.past, state.present].slice(-20),
      present: action.rows,
      future: state.future.slice(1),
    }
  }
  return state
}

function toPayload(rows: EditableRow[]): DraftRowInput[] {
  return rows.map((row) => ({
    ...(row.row_id.startsWith('new-') ? {} : { row_id: row.row_id }),
    data: row.data,
  }))
}

function makeNewRow(): EditableRow {
  return {
    row_id: `new-${crypto.randomUUID()}`,
    data: Object.fromEntries(ROW_FIELDS.map(({ key }) => [key, ''])),
    validation_errors: ['Complete required payroll fields.'],
  }
}

export default function DraftRowsEditor({
  run,
  onSaved,
}: {
  run: Run
  onSaved: (updated: Run) => void
}) {
  const initialRows = fromServer(run.draft_rows)
  const [history, dispatch] = useReducer(historyReducer, {
    past: [],
    present: initialRows,
    future: [],
  })
  const [localRows, setLocalRows] = useState(initialRows)
  const [optimisticRows, setOptimisticRows] = useOptimistic<
    EditableRow[],
    EditableRow[]
  >(history.present, (_current, next) => next)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const dirty = JSON.stringify(localRows) !== JSON.stringify(history.present)

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target
      if (
        target instanceof HTMLElement &&
        ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
      ) return
      if (!(event.ctrlKey || event.metaKey)) return
      if (event.key.toLowerCase() === 'z' && !event.shiftKey) {
        event.preventDefault()
        void moveHistory('undo')
      } else if (event.key.toLowerCase() === 'y' || (event.key.toLowerCase() === 'z' && event.shiftKey)) {
        event.preventDefault()
        void moveHistory('redo')
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  })

  async function persist(nextRows: EditableRow[], operation: 'commit' | 'undo' | 'redo') {
    setBusy(true)
    setError('')
    setNotice('')
    startTransition(async () => {
      setOptimisticRows(nextRows)
      try {
        const updated = await updateDraft(run.id, toPayload(nextRows))
        const savedRows = fromServer(updated.draft_rows)
        setOptimisticRows(savedRows)
        dispatch(
          operation === 'commit'
            ? { type: 'commit', rows: savedRows }
            : { type: operation, rows: savedRows },
        )
        setLocalRows(savedRows)
        onSaved(updated)
        setNotice(operation === 'undo' ? 'Draft change undone and saved.' : operation === 'redo' ? 'Draft change redone and saved.' : 'Draft changes saved.')
      } catch (requestError) {
        setError(requestError instanceof Error ? `Draft changes were not saved: ${requestError.message}` : 'Draft changes were not saved. Try again.')
      } finally {
        setBusy(false)
      }
    })
  }

  async function moveHistory(direction: 'undo' | 'redo') {
    if (busy) return
    const target = direction === 'undo' ? history.past[history.past.length - 1] : history.future[0]
    if (!target) return
    await persist(target, direction)
  }

  function updateRow(rowId: string, key: string, value: string) {
    setLocalRows((current) => current.map((row) =>
      row.row_id === rowId
        ? { ...row, data: { ...row.data, [key]: value } }
        : row,
    ))
  }

  function addRow() {
    void persist([...localRows, makeNewRow()], 'commit')
  }

  function removeRow(rowId: string) {
    void persist(localRows.filter((row) => row.row_id !== rowId), 'commit')
  }

  return (
    <section className="draft-editor" aria-labelledby="draft-editor-heading">
      <div className="detail-section__heading">
        <div><h3 id="draft-editor-heading">Draft review</h3><p>Edit rows, save validation, then process when ready.</p></div>
        <div className="draft-editor__history">
          <button aria-label="Undo last saved draft change" className="button button--secondary button--small" disabled={busy || history.past.length === 0} onClick={() => void moveHistory('undo')} type="button"><Undo2 size={15} /> Undo</button>
          <button aria-label="Redo last undone draft change" className="button button--secondary button--small" disabled={busy || history.future.length === 0} onClick={() => void moveHistory('redo')} type="button"><Redo2 size={15} /> Redo</button>
        </div>
      </div>
      {error && <div className="inline-error" role="alert">{error}</div>}
      {notice && <div className="auth-notice" role="status">{notice}</div>}
      <div className="table-scroll">
        <table className="data-table draft-table">
          <thead><tr>{ROW_FIELDS.map((field) => <th key={field.key}>{field.label}</th>)}<th>Validation</th><th><span className="sr-only">Remove row</span></th></tr></thead>
          <tbody>{optimisticRows.map((row) => (
            <tr key={row.row_id}>
              {ROW_FIELDS.map(({ key, label }) => (
                <td key={key}><label className="sr-only" htmlFor={`draft-${row.row_id}-${key}`}>{label} for row {row.row_id}</label><input id={`draft-${row.row_id}-${key}`} disabled={busy} onChange={(event) => updateRow(row.row_id, key, event.target.value)} value={localRows.find((item) => item.row_id === row.row_id)?.data[key] || ''} /></td>
              ))}
              <td>{row.validation_errors.length ? row.validation_errors.join('; ') : 'Valid'}</td>
              <td><button aria-label={`Remove row ${row.row_id}`} className="icon-button" disabled={busy} onClick={() => removeRow(row.row_id)} type="button"><Trash2 size={16} /></button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <div className="draft-editor__footer">
        <button className="button button--secondary" disabled={busy} onClick={addRow} type="button"><Plus size={16} /> Add row</button>
        <button className="button button--primary" disabled={busy || !dirty} onClick={() => void persist(localRows, 'commit')} type="button"><Save size={16} /> {busy ? 'Saving…' : 'Save draft'}</button>
      </div>
      <p className="form-hint">Undo/redo saves each restored version to the API. Only the most recent 20 saved changes can be undone.</p>
    </section>
  )
}
