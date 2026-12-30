"use client";

import React from "react";
import { WarningCircle } from "@phosphor-icons/react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error?.message || "An unexpected interface error occurred.",
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="max-w-2xl mx-auto px-4 py-16">
          <div className="bg-card border border-rule rounded-lg p-6">
            <div className="flex items-center gap-2 text-terracotta font-medium mb-2">
              <WarningCircle size={20} weight="regular" aria-hidden="true" />
              <span>Unable to render this view</span>
            </div>
            <p className="text-sm text-stone mb-4">{this.state.message}</p>
            <button
              type="button"
              className="ui-btn ui-btn-secondary"
              onClick={() => window.location.reload()}
            >
              Reload page
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
