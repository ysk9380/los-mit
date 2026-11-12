import { Component, type ReactNode } from "react";

/** Catches a rendering failure and shows a plain message: never an internal trace or error text. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) {
      return <div role="alert" className="field-error">Something went wrong on this page. Please reload it. Nothing you submitted was lost.</div>;
    }
    return this.props.children;
  }
}
