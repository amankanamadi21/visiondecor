import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

/**
 * Without this, any uncaught render error anywhere in the tree unmounts
 * the whole app and leaves a blank page with zero clue what happened —
 * exactly what a user reported (2026-09-18) before this existed. Catches
 * the error, shows it plainly (message + component stack), and offers a
 * reload — never silently swallows it.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // eslint-disable-next-line no-console
    console.error("Uncaught render error:", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="error-boundary" role="alert">
          <span className="error-boundary__icon" aria-hidden="true">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="M12 4 2.5 20h19zM12 10v4M12 17v.01" /></svg>
          </span>
          <h1>Something went wrong</h1>
          <p>The page hit an unexpected error and couldn't continue rendering.</p>
          <pre className="error-boundary__detail">{this.state.error.message}</pre>
          <button type="button" className="button-primary" onClick={() => window.location.reload()}>
            Try again
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
