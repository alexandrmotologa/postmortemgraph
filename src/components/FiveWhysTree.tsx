"use client";

import { useState } from "react";
import {
  CheckCircle,
  Link as LinkIcon,
  PencilSimple,
  Trash,
  Warning,
  X,
} from "@phosphor-icons/react";
import type { TimelineEvent, WhyNode } from "@/lib/types";

interface FiveWhysTreeProps {
  whys: WhyNode[];
  timeline: TimelineEvent[];
  activeWhyId: string | null;
  onSelectWhy: (node: WhyNode) => void;
  onUpdateWhy: (
    whyId: string,
    action: "UPDATE" | "REMOVE",
    statement?: string,
    supportingEventIds?: string[],
  ) => Promise<void>;
  readOnly?: boolean;
}

export function FiveWhysTree({
  whys,
  timeline,
  activeWhyId,
  onSelectWhy,
  onUpdateWhy,
  readOnly = false,
}: FiveWhysTreeProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftStatement, setDraftStatement] = useState("");
  const [draftEventIds, setDraftEventIds] = useState<string[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);

  const startEdit = (node: WhyNode) => {
    setEditingId(node.id);
    setDraftStatement(node.statement);
    setDraftEventIds(node.supporting_event_ids);
  };

  const toggleEventId = (eid: string) => {
    setDraftEventIds((prev) =>
      prev.includes(eid) ? prev.filter((id) => id !== eid) : [...prev, eid],
    );
  };

  const handleSave = async (whyId: string) => {
    setBusyId(whyId);
    try {
      await onUpdateWhy(whyId, "UPDATE", draftStatement, draftEventIds);
      setEditingId(null);
    } finally {
      setBusyId(null);
    }
  };

  const handleRemove = async (whyId: string) => {
    setBusyId(whyId);
    try {
      await onUpdateWhy(whyId, "REMOVE");
      if (editingId === whyId) {
        setEditingId(null);
      }
    } finally {
      setBusyId(null);
    }
  };

  const unverifiedCount = whys.filter(
    (w) => w.evidence_status === "HYPOTHESIS_UNVERIFIED",
  ).length;

  return (
    <section
      aria-label="Evidence-linked 5-Whys causal tree"
      className="bg-card border border-rule rounded-lg p-4 sm:p-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-5 border-b border-rule">
        <div>
          <h2 className="font-serif text-xl font-semibold text-ink">
            5-Whys causal tree
          </h2>
          <p className="text-sm text-stone mt-1">
            Select any causal node to highlight its backing UTC log events above.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="ui-badge bg-pine-bg text-pine border border-pine/25">
            <CheckCircle size={13} weight="bold" aria-hidden="true" />
            <span>{whys.length - unverifiedCount} backed</span>
          </span>
          {unverifiedCount > 0 && (
            <span className="ui-badge bg-amber-bg text-amber border border-amber/30">
              <Warning size={13} weight="bold" aria-hidden="true" />
              <span>{unverifiedCount} unverified</span>
            </span>
          )}
        </div>
      </div>

      <ol className="relative mt-6 space-y-4">
        {/* Continuous vertical 1px structural connector */}
        <div
          aria-hidden="true"
          className="hidden sm:block absolute left-[15px] top-5 bottom-5 w-px bg-rule-strong"
        />

        {whys.map((node, index) => {
          const isActive = activeWhyId === node.id;
          const isHypothesis = node.evidence_status === "HYPOTHESIS_UNVERIFIED";
          const isEditing = editingId === node.id;

          return (
            <li
              key={node.id}
              className="relative sm:pl-11 print-avoid-break"
            >
              {/* Node indicator dot along the vertical tree line */}
              <span
                aria-hidden="true"
                className={`hidden sm:flex items-center justify-center absolute left-0 top-4 w-8 h-8 rounded-full border font-mono tabular-nums text-[11px] font-semibold bg-card ${
                  isHypothesis
                    ? "border-amber text-amber"
                    : isActive
                      ? "border-slate-blue text-slate-blue bg-slate-blue-bg"
                      : "border-pine text-pine"
                }`}
              >
                {node.level === 0 ? "S" : `W${node.level}`}
              </span>

              <div
                onClick={() => !isEditing && onSelectWhy(node)}
                role={isEditing ? undefined : "button"}
                tabIndex={isEditing ? undefined : 0}
                onKeyDown={(e) => {
                  if (!isEditing && (e.key === "Enter" || e.key === " ")) {
                    e.preventDefault();
                    onSelectWhy(node);
                  }
                }}
                className={`rounded-lg border p-4 transition-colors ${
                  !isEditing ? "cursor-pointer" : ""
                } ${
                  isActive
                    ? "border-slate-blue bg-slate-blue-bg/35"
                    : isHypothesis
                      ? "border-amber/40 bg-amber-bg/45 hover:border-amber/60"
                      : "border-rule bg-paper hover:border-rule-strong"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-stone">
                      {node.label}
                    </span>
                    <span
                      className={`ui-badge border ${
                        isHypothesis
                          ? "bg-amber-bg text-amber border-amber/30"
                          : "bg-pine-bg text-pine border-pine/25"
                      }`}
                    >
                      {isHypothesis ? (
                        <Warning size={12} weight="bold" aria-hidden="true" />
                      ) : (
                        <CheckCircle size={12} weight="bold" aria-hidden="true" />
                      )}
                      <span>
                        {isHypothesis ? "HYPOTHESIS_UNVERIFIED" : "EVIDENCE_BACKED"}
                      </span>
                    </span>
                  </div>

                  {!readOnly && !isEditing && (
                    <div
                      className="no-print flex items-center gap-1.5"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        className="ui-btn ui-btn-secondary py-1 px-2.5 text-xs"
                        onClick={() => startEdit(node)}
                      >
                        <PencilSimple size={13} aria-hidden="true" />
                        <span>Edit<span className="sr-only"> {node.label}</span></span>
                      </button>
                      {isHypothesis && (
                        <button
                          type="button"
                          className="ui-btn ui-btn-danger py-1 px-2.5 text-xs"
                          disabled={busyId === node.id}
                          onClick={() => handleRemove(node.id)}
                        >
                          <Trash size={13} aria-hidden="true" />
                          <span>Remove<span className="sr-only"> {node.label}</span></span>
                        </button>
                      )}
                    </div>
                  )}
                </div>

                {isEditing ? (
                  <div
                    className="mt-3 space-y-3"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <label className="block text-xs font-medium text-stone">
                      Causal statement (remove hedging terms such as &quot;maybe&quot; or &quot;probably&quot; once verified)
                      <textarea
                        value={draftStatement}
                        onChange={(e) => setDraftStatement(e.target.value)}
                        rows={3}
                        className="mt-1.5 w-full rounded-md border border-rule-strong bg-card px-3 py-2 text-sm text-ink"
                      />
                    </label>
                    <div>
                      <span className="block text-xs font-medium text-stone mb-1.5">
                        Attach supporting UTC events
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {timeline.map((ev) => {
                          const checked = draftEventIds.includes(ev.id);
                          return (
                            <button
                              key={ev.id}
                              type="button"
                              onClick={() => toggleEventId(ev.id)}
                              className={`ui-badge border cursor-pointer transition-colors ${
                                checked
                                  ? "bg-slate-blue text-white border-slate-blue"
                                  : "bg-card text-stone border-rule-strong hover:text-ink"
                              }`}
                            >
                              <span className="font-mono">{ev.id}</span>
                              <span className="hidden sm:inline max-w-[140px] truncate font-normal">
                                {ev.actor}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <button
                        type="button"
                        className="ui-btn ui-btn-pine text-xs py-1.5 px-3"
                        disabled={busyId === node.id || draftStatement.trim().length < 5}
                        onClick={() => handleSave(node.id)}
                      >
                        {busyId === node.id ? "Saving..." : "Save evidence"}
                      </button>
                      <button
                        type="button"
                        className="ui-btn ui-btn-secondary text-xs py-1.5 px-3"
                        onClick={() => setEditingId(null)}
                      >
                        <X size={13} aria-hidden="true" />
                        <span>Cancel</span>
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <p className="mt-2.5 text-sm sm:text-[15px] leading-relaxed text-ink max-w-[75ch]">
                      {node.statement}
                    </p>
                    {node.hypothesis_reason && (
                      <p className="mt-2 text-xs text-amber">
                        {node.hypothesis_reason}
                      </p>
                    )}
                    <div className="mt-3 flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex items-center gap-1 text-xs text-stone mr-1">
                        <LinkIcon size={12} aria-hidden="true" />
                        <span>Evidence:</span>
                      </span>
                      {node.supporting_event_ids.length > 0 ? (
                        node.supporting_event_ids.map((eid) => (
                          <span
                            key={eid}
                            className={`ui-badge font-mono tabular-nums border ${
                              isActive
                                ? "bg-slate-blue text-white border-slate-blue"
                                : "bg-card text-ink border-rule-strong"
                            }`}
                          >
                            {eid}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs italic text-amber">
                          No supporting event attached
                        </span>
                      )}
                    </div>
                  </>
                )}
              </div>

              {index < whys.length - 1 && (
                <div className="sm:hidden flex justify-center py-1 text-xs font-mono text-stone" aria-hidden="true">
                  &darr;
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
