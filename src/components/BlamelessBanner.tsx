"use client";

import { useState } from "react";
import { ArrowCounterClockwise, CheckCircle, ShieldWarning } from "@phosphor-icons/react";
import type { BlameFinding } from "@/lib/types";

interface BlamelessBannerProps {
  findings: BlameFinding[];
  onResolve: (
    findingId: string,
    action: "REWRITE" | "ACKNOWLEDGE" | "REOPEN",
    customRewrite?: string,
  ) => Promise<void>;
  readOnly?: boolean;
}

export function BlamelessBanner({
  findings,
  onResolve,
  readOnly = false,
}: BlamelessBannerProps) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  if (findings.length === 0) {
    return (
      <section className="bg-pine-bg border border-pine/25 rounded-lg px-4 py-3 flex items-center gap-2.5 text-sm text-pine">
        <CheckCircle size={18} weight="bold" className="shrink-0" aria-hidden="true" />
        <span>Blameless language scan passed. Zero individual blame phrases found.</span>
      </section>
    );
  }

  const openCount = findings.filter((f) => f.status === "OPEN").length;

  const runAction = async (
    finding: BlameFinding,
    action: "REWRITE" | "ACKNOWLEDGE" | "REOPEN",
  ) => {
    setBusyId(finding.id);
    try {
      await onResolve(
        finding.id,
        action,
        action === "REWRITE" ? drafts[finding.id] ?? finding.suggested_rewrite : undefined,
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <section
      aria-label="Blameless language scanner"
      className="bg-card border border-rule rounded-lg p-4 sm:p-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-4 border-b border-rule">
        <div className="flex items-start gap-2.5">
          <ShieldWarning
            size={20}
            weight="bold"
            className={`shrink-0 mt-0.5 ${openCount > 0 ? "text-terracotta" : "text-pine"}`}
            aria-hidden="true"
          />
          <div>
            <h2 className="font-serif text-lg font-semibold text-ink">
              Blameless language review
            </h2>
            <p className="text-sm text-stone mt-0.5">
              {openCount > 0
                ? `${openCount} finding${openCount === 1 ? "" : "s"} must be rewritten or acknowledged before Engineering Lead sign-off.`
                : "All blame-language findings have been rewritten or acknowledged."}
            </p>
          </div>
        </div>
        <span
          className={`ui-badge border ${
            openCount > 0
              ? "bg-terracotta-bg text-terracotta border-terracotta/30"
              : "bg-pine-bg text-pine border-pine/25"
          }`}
        >
          {openCount > 0 ? `${openCount} open` : "Resolved"}
        </span>
      </div>

      <div className="mt-4 space-y-4">
        {findings.map((finding) => {
          const isOpen = finding.status === "OPEN";
          const currentDraft = drafts[finding.id] ?? finding.suggested_rewrite;
          return (
            <div
              key={finding.id}
              className={`rounded-md border p-4 ${
                isOpen
                  ? "border-terracotta/35 bg-terracotta-bg/50"
                  : "border-rule bg-paper"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-mono font-semibold text-ink">{finding.id}</span>
                  <span className="ui-badge bg-card border border-rule text-stone font-mono">
                    {finding.target_id}
                  </span>
                  <span className="text-terracotta font-medium">
                    Matched: &quot;{finding.matched_phrase}&quot;
                  </span>
                </div>
                <span
                  className={`ui-badge border ${
                    isOpen
                      ? "bg-card text-terracotta border-terracotta/30"
                      : "bg-pine-bg text-pine border-pine/25"
                  }`}
                >
                  {finding.status}
                </span>
              </div>

              <p className="mt-2 text-xs text-stone">
                Original excerpt: <span className="text-ink">&quot;{finding.original_text}&quot;</span>
              </p>

              {isOpen && !readOnly ? (
                <div className="mt-3 space-y-2.5">
                  <label className="block text-xs font-medium text-stone">
                    Proposed systemic rewrite
                    <textarea
                      value={currentDraft}
                      onChange={(e) =>
                        setDrafts((prev) => ({ ...prev, [finding.id]: e.target.value }))
                      }
                      rows={2}
                      className="mt-1 w-full rounded-md border border-rule-strong bg-card px-3 py-2 text-sm text-ink"
                    />
                  </label>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      className="ui-btn ui-btn-pine text-xs py-1.5 px-3"
                      disabled={busyId === finding.id}
                      onClick={() => runAction(finding, "REWRITE")}
                    >
                      Apply systemic rewrite
                    </button>
                    <button
                      type="button"
                      className="ui-btn ui-btn-secondary text-xs py-1.5 px-3"
                      disabled={busyId === finding.id}
                      onClick={() => runAction(finding, "ACKNOWLEDGE")}
                    >
                      Acknowledge quote
                    </button>
                  </div>
                </div>
              ) : (
                <div className="mt-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <p className="text-sm text-ink">
                    <span className="font-medium text-pine">Systemic phrasing:</span>{" "}
                    {finding.suggested_rewrite}
                  </p>
                  {!readOnly && (
                    <button
                      type="button"
                      className="ui-btn ui-btn-secondary text-xs py-1 px-2.5 self-start sm:self-auto"
                      disabled={busyId === finding.id}
                      onClick={() => runAction(finding, "REOPEN")}
                    >
                      <ArrowCounterClockwise size={13} aria-hidden="true" />
                      <span>Reopen</span>
                    </button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
