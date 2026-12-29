import React from "react";
import { IconAlertTriangle, IconRefresh } from "../Icons";

interface PanelErrorBoundaryProps {
  panelName?: string;
  children: React.ReactNode;
}

interface PanelErrorBoundaryState {
  hasError: boolean;
  message: string;
}

/**
 * Isolates rendering errors within an individual dashboard panel so a crash in
 * one chart or agent card never breaks the rest of the workspace.
 */
export class PanelErrorBoundary extends React.Component<
  PanelErrorBoundaryProps,
  PanelErrorBoundaryState
> {
  constructor(props: PanelErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: unknown): PanelErrorBoundaryState {
    const message =
      error instanceof Error && error.message
        ? error.message
        : "An unexpected rendering error occurred in this panel.";
    return { hasError: true, message };
  }

  handleReset = () => {
    this.setState({ hasError: false, message: "" });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="panel-error-boundary" role="alert">
          <div className="panel-error-boundary-head">
            <IconAlertTriangle size={18} />
            <strong>
              {this.props.panelName ? `${this.props.panelName} unavailable` : "Panel unavailable"}
            </strong>
          </div>
          <p className="panel-error-boundary-msg">{this.state.message}</p>
          <button type="button" className="btn-collapse-toggle" onClick={this.handleReset}>
            <IconRefresh size={14} />
            <span>Retry Panel</span>
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
