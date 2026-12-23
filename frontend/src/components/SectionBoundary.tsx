import {
  Component,
  Suspense,
  useState,
  type ErrorInfo,
  type ReactNode,
} from 'react'

interface BoundaryState {
  error: Error | null
}

class ErrorBoundary extends Component<
  { children: ReactNode; onRetry: () => void },
  BoundaryState
> {
  state: BoundaryState = { error: null }

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { error }
  }

  componentDidCatch(error: Error, _info: ErrorInfo): void {
    console.error('Workspace section failed to render.', error)
  }

  render() {
    if (this.state.error) {
      return (
        <div className="error-panel section-error" role="alert">
          <div>
            <strong>This section could not be displayed.</strong>
            <p>{this.state.error.message}</p>
          </div>
          <button className="button button--secondary" onClick={this.props.onRetry} type="button">
            Retry section
          </button>
        </div>
      )
    }
    return this.props.children
  }
}

export default function SectionBoundary({
  children,
  label,
}: {
  children: ReactNode
  label: string
}) {
  return (
    <RetryableBoundary label={label}>
      {children}
    </RetryableBoundary>
  )
}

function RetryableBoundary({
  children,
  label,
}: {
  children: ReactNode
  label: string
}) {
  const [attempt, setAttempt] = useState(0)
  return (
    <ErrorBoundary key={`${label}:${attempt}`} onRetry={() => setAttempt((value) => value + 1)}>
      <Suspense fallback={<SectionSkeleton label={label} />}>{children}</Suspense>
    </ErrorBoundary>
  )
}

function SectionSkeleton({ label }: { label: string }) {
  return (
    <div className="page-content section-skeleton" role="status" aria-label={`Loading ${label}`}>
      <div className="skeleton-line skeleton-line--heading" />
      <div className="skeleton-grid"><span /><span /><span /></div>
      <div className="skeleton-line" /><div className="skeleton-line skeleton-line--short" />
      <span className="sr-only">Loading {label}…</span>
    </div>
  )
}
