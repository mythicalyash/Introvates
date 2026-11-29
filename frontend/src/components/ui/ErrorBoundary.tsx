import { Component, type ReactNode } from 'react'
import { AlertTriangle, RotateCcw } from 'lucide-react'

interface RootBoundaryState {
  hasError: boolean
  safeMessage: string
}

/**
 * Top-level UI error boundary guaranteeing stack traces are never exposed to end users.
 */
export class RootErrorBoundary extends Component<
  { children: ReactNode },
  RootBoundaryState
> {
  state: RootBoundaryState = {
    hasError: false,
    safeMessage: '',
  }

  static getDerivedStateFromError(error: Error): RootBoundaryState {
    const raw = (error?.message ?? '').split('\n')[0]?.trim() ?? ''
    const isTechnicalTrace =
      raw.includes('at ') ||
      raw.includes('Traceback') ||
      raw.length > 180
    return {
      hasError: true,
      safeMessage:
        !raw || isTechnicalTrace
          ? 'The view encountered an unexpected rendering condition.'
          : raw,
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="mx-auto my-12 max-w-xl space-y-4 rounded-2xl border border-danger/40 bg-danger-light/40 p-6 text-sm text-red-950"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-700" />
            <div className="space-y-1">
              <h2 className="font-semibold text-red-900">
                Display temporarily interrupted
              </h2>
              <p className="text-xs text-red-800">{this.state.safeMessage}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() =>
                this.setState({ hasError: false, safeMessage: '' })
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 bg-bg-card px-3 py-1.5 text-xs font-medium text-red-900 transition hover:bg-red-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Recover View
            </button>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
