import { Component, type ReactNode } from "react";

/** Keeps a failure in one part of the page from blanking the rest of it. */
export class ErrorBoundary extends Component<{ fallback: ReactNode; children: ReactNode }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}
