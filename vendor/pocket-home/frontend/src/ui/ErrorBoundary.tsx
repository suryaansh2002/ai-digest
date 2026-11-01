import { Component, type ErrorInfo, type ReactNode } from 'react';

/** Last-resort screen if something crashes, so the app never goes blank. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('App crashed', error, info.componentStack);
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
        <h1 className="font-pixel text-2xl">Something went wrong</h1>
        <p className="max-w-xs text-sm">Your home is safe. Reload to try again.</p>
        <button className="pixel-btn" onClick={() => location.reload()}>
          Reload
        </button>
      </div>
    );
  }
}
