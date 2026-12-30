"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckCircle, FileText, Lock, XCircle } from "@phosphor-icons/react";
import type { IncidentRecord } from "@/lib/types";

interface SignOffGateProps {
  incident: IncidentRecord;
  onReview: (decision: "APPROVE" | "REJECT", reviewerName: string, note: string) => Promise<void>;
}

export function SignOffGate({ incident, onReview }: SignOffGateProps) {
  const [reviewerName, setReviewerName] = useState(incident.reviewer_name || "");
  const [note, setNote] = useState(incident.review_note || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const openBlameCount = incident.blame_findings.filter((f) => f.status === "OPEN").length;
  const unverifiedCount = incident.whys.filter(
    (w) => w.evidence_status === "HYPOTHESIS_UNVERIFIED",
  ).length;
  const isApproved = incident.status === "APPROVED";
  const isRejected = incident.status === "REJECTED";

  const handleDecision = async (decision: "APPROVE" | "REJECT") => {
    setError(null);
    if (reviewerName.trim().length < 2) {
      setError("Enter the engineering lead name before recording sign-off.");
      return;
    }
    setBusy(true);
    try {
      await onReview(decision, reviewerName.trim(), note.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save review decision.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      aria-label="Engineering Lead approval gate"
      className="bg-card border border-rule rounded-lg p-4 sm:p-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-rule">
        <div className="flex items-start gap-2.5">
          {isApproved ? (
            <CheckCircle size={20} weight="bold" className="text-pine shrink-0 mt-0.5" aria-hidden="true" />
          ) : isRejected ? (
            <XCircle size={20} weight="bold" className="text-terracotta shrink-0 mt-0.5" aria-hidden="true" />
          ) : (
            <Lock size={20} weight="bold" className="text-slate-blue shrink-0 mt-0.5" aria-hidden="true" />
          )}
          <div>
            <h2 className="font-serif text-lg font-semibold text-ink">
              Engineering Lead approval gate
            </h2>
            <p className="text-sm text-stone mt-0.5">
              {isApproved
                ? `Approved by ${incident.reviewer_name} on ${incident.approved_at}. Snapshot locked for stakeholder distribution.`
                : isRejected
                  ? `Revision requested by ${incident.reviewer_name}. Address notes below and re-approve.`
                  : "Workflow paused at LangGraph interrupt() checkpoint until reviewed and signed off."}
            </p>
          </div>
        </div>

        <Link
          href={`/report/${encodeURIComponent(incident.id)}`}
          className="ui-btn ui-btn-secondary self-start sm:self-auto"
        >
          <FileText size={15} aria-hidden="true" />
          <span>Open A4 report</span>
        </Link>
      </div>

      {!isApproved && (
        <div className="mt-4 space-y-4">
          {openBlameCount > 0 && (
            <p className="text-xs text-terracotta bg-terracotta-bg border border-terracotta/25 rounded-md px-3 py-2">
              Approval is blocked until {openBlameCount} open blame-language finding
              {openBlameCount === 1 ? " is" : "s are"} rewritten or acknowledged.
            </p>
          )}
          {unverifiedCount > 0 && (
            <p className="text-xs text-amber bg-amber-bg border border-amber/25 rounded-md px-3 py-2">
              Advisory: {unverifiedCount} unverified hypothesis node
              {unverifiedCount === 1 ? " remains" : "s remain"} in the 5-Whys tree. Attach logs or remove if speculative.
            </p>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="block text-xs font-medium text-stone">
              Reviewer name
              <input
                type="text"
                value={reviewerName}
                onChange={(e) => setReviewerName(e.target.value)}
                placeholder="Elena Vance, Staff SRE"
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-3 py-2 text-sm text-ink"
              />
            </label>
            <label className="block text-xs font-medium text-stone">
              Review note (optional)
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Verified timestamps against RDS metrics"
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-3 py-2 text-sm text-ink"
              />
            </label>
          </div>

          {error && (
            <p role="alert" className="text-xs text-terracotta">
              {error}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              className="ui-btn ui-btn-pine"
              disabled={busy || openBlameCount > 0}
              onClick={() => handleDecision("APPROVE")}
            >
              <CheckCircle size={15} aria-hidden="true" />
              <span>{busy ? "Signing off..." : "Approve & lock report"}</span>
            </button>
            <button
              type="button"
              className="ui-btn ui-btn-danger"
              disabled={busy}
              onClick={() => handleDecision("REJECT")}
            >
              <XCircle size={15} aria-hidden="true" />
              <span>Request revision</span>
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
