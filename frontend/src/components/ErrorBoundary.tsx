import { Component, type ErrorInfo, type ReactNode } from 'react'
import Alert from '@mui/material/Alert'
import AlertTitle from '@mui/material/AlertTitle'
import Button from '@mui/material/Button'

export interface ErrorBoundaryProps {
  children: ReactNode
  /** What failed, in the driver's words: "the route map". */
  region: string
  /** Optional custom fallback; gets a `reset` that renders the children again. */
  fallback?: (reset: () => void) => ReactNode
}

interface ErrorBoundaryState {
  failed: boolean
}

/** Keeps a crash in one region (form, results, map) from blanking the whole page. */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { failed: false }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { failed: true }
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    // createRoot's onCaughtError reports it too; this keeps the region name with the stack.
    console.error(`Error in ${this.props.region}`, error, info.componentStack)
  }

  reset = (): void => {
    this.setState({ failed: false })
  }

  render(): ReactNode {
    if (!this.state.failed) return this.props.children
    if (this.props.fallback) return this.props.fallback(this.reset)
    return (
      <Alert
        severity="error"
        role="alert"
        action={
          <Button color="inherit" variant="outlined" onClick={this.reset}>
            Try again
          </Button>
        }
      >
        <AlertTitle>Something went wrong</AlertTitle>
        {`We couldn't show ${this.props.region}.`}
      </Alert>
    )
  }
}
