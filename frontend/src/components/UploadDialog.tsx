import { startTransition, useOptimistic, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from 'react'
import { FileUp, Upload, X } from 'lucide-react'
import { createDraft } from '../api/runs'
import type { Run } from '../api/types'

export default function UploadDialog({
  onClose,
  onUploaded,
}: {
  onClose: () => void
  onUploaded: (run: Run) => void
}) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [optimisticFilename, setOptimisticFilename] = useOptimistic<string | null, string>(
    null,
    (_current, nextFilename) => nextFilename,
  )

  function selectFile(nextFile: File | undefined) {
    setError('')
    if (!nextFile) return

    if (!nextFile.name.toLowerCase().endsWith('.csv')) {
      setFile(null)
      setError('Choose a CSV file to continue.')
      return
    }

    setFile(nextFile)
  }

  function handleDrop(event: DragEvent<HTMLButtonElement>) {
    event.preventDefault()
    setDragging(false)
    selectFile(event.dataTransfer.files[0])
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) return

    setLoading(true)
    setError('')

    startTransition(async () => {
      setOptimisticFilename(file.name)
      try {
        const run = await createDraft(file)
        onUploaded(run)
      } catch (requestError) {
        setError(requestError instanceof Error ? `Draft was not created: ${requestError.message}` : 'Draft was not created. Please try again.')
      } finally {
        setLoading(false)
      }
    })
  }

  return (
    <div
      className="dialog-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget && !loading) onClose()
      }}
    >
      <section
        className="dialog upload-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="upload-dialog-title"
      >
        <div className="dialog__heading">
          <div>
            <p className="eyebrow">NEW PAYROLL RUN</p>
            <h2 id="upload-dialog-title">Upload payroll file</h2>
          </div>
          <button
            className="icon-button"
            type="button"
            onClick={onClose}
            disabled={loading}
            aria-label="Close upload dialog"
          >
            <X size={20} />
          </button>
        </div>

        <p className="dialog__intro">
          Choose a CSV file to create a draft. Review row validation and save
          your changes before explicitly processing it.
        </p>
        {optimisticFilename && <div className="auth-notice" role="status">Creating draft for {optimisticFilename}…</div>}

        <form onSubmit={handleSubmit}>
          <button
            className={`upload-dropzone ${dragging ? 'is-dragging' : ''}`}
            type="button"
            onClick={() => fileInput.current?.click()}
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
          >
            <span className="upload-dropzone__icon">
              <FileUp size={22} />
            </span>
            <strong>
              {file ? file.name : 'Drop your CSV here, or browse files'}
            </strong>
            <small>
              {file
                ? `${(file.size / 1024).toFixed(1)} KB · Ready to upload`
                : 'CSV file · Use a payroll export with the required columns'}
            </small>
          </button>
          <input
            ref={fileInput}
            className="sr-only"
            type="file"
            accept=".csv,text/csv"
            onChange={(event: ChangeEvent<HTMLInputElement>) => selectFile(event.target.files?.[0])}
            aria-label="Choose a payroll CSV file"
          />

          {error && (
            <div className="inline-error upload-dialog__error" role="alert">
              {error}
            </div>
          )}

          <div className="dialog__actions">
            <button
              className="button button--secondary"
              type="button"
              onClick={onClose}
              disabled={loading}
            >
              Cancel
            </button>
            <button
              className="button button--primary"
              type="submit"
              disabled={!file || loading}
            >
              {loading ? (
                <span className="spinner spinner--light" />
              ) : (
                <Upload size={17} />
              )}
              {loading ? 'Creating draft…' : 'Create draft'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
