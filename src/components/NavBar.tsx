"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CheckSquare, FileText, GitBranch } from "@phosphor-icons/react";

export function NavBar() {
  const pathname = usePathname();
  const isStudio = pathname === "/";
  const isActions = pathname.startsWith("/actions");
  const isReport = pathname.startsWith("/report");

  return (
    <header className="no-print sticky top-0 z-30 bg-paper/95 backdrop-blur-[2px] border-b border-rule">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
        <Link
          href="/"
          className="inline-flex items-center gap-2 text-ink hover:opacity-80 transition-opacity shrink-0 whitespace-nowrap"
        >
          <GitBranch size={18} weight="bold" className="text-terracotta" aria-hidden="true" />
          <span className="font-serif font-semibold text-base sm:text-lg tracking-tight">
            postmortemgraph
          </span>
        </Link>

        <nav aria-label="Primary navigation" className="flex items-center gap-1 sm:gap-2">
          <Link
            href="/"
            className={`ui-tab inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
              isStudio
                ? "bg-tint text-ink border border-rule-strong"
                : "text-stone hover:text-ink hover:bg-tint/60 border border-transparent"
            }`}
          >
            <GitBranch size={15} weight="regular" aria-hidden="true" />
            <span>Studio</span>
          </Link>
          <Link
            href="/actions"
            className={`ui-tab inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
              isActions
                ? "bg-tint text-ink border border-rule-strong"
                : "text-stone hover:text-ink hover:bg-tint/60 border border-transparent"
            }`}
          >
            <CheckSquare size={15} weight="regular" aria-hidden="true" />
            <span>Actions</span>
          </Link>
          {isReport && (
            <span className="ui-tab inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-sm font-medium bg-slate-blue-bg text-slate-blue border border-slate-blue/25">
              <FileText size={15} weight="regular" aria-hidden="true" />
              <span>A4 Report</span>
            </span>
          )}
        </nav>
      </div>
    </header>
  );
}
