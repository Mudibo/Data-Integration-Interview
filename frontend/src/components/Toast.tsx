import { CheckCircle2, X } from 'lucide-react'

export default function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  if (!message) return null

  return (
    <div className="toast" role="status" aria-live="polite">
      <CheckCircle2 size={18} />
      <span>{message}</span>
      <button
        className="icon-button"
        type="button"
        onClick={onClose}
        aria-label="Dismiss notification"
      >
        <X size={16} />
      </button>
    </div>
  )
}
