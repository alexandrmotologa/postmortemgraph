"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle,
  Clock,
  FileText,
  PauseCircle,
  Play,
  Trash,
  Warning,
  WarningCircle,
} from "@phosphor-icons/react";
import { BlamelessBanner } from "@/components/BlamelessBanner";
import { FiveWhysTree } from "@/components/FiveWhysTree";
import { SignOffGate } from "@/components/SignOffGate";
import { TimelineRibbon } from "@/components/TimelineRibbon";
import {
  deleteIncident,
  fetchIncidents,
  fetchSeeds,
  formatMinutes,
  streamAnalyzeIncident,
  submitReview,
  updateBlame,
  updateWhy,
} from "@/lib/api";
import type {
  IncidentRecord,
  PipelineStep,
  SeedIncident,
  Severity,
  WhyNode,
} from "@/lib/types";

const MAX_CHARS = 25000;

function statusBadgeStyle(status: string): string {
  switch (status) {
    case "APPROVED":
      return "bg-pine-bg text-pine border-pine/25";
    case "REJECTED":
      return "bg-terracotta-bg text-terracotta border-terracotta/30";
    default:
      return "bg-slate-blue-bg text-slate-blue border-slate-blue/25";
  }
}

export default function StudioPage() {
  const [seeds, setSeeds] = useState<SeedIncident[]>([]);
  const [history, setHistory] = useState<IncidentRecord[]>([]);
  const [activeIncident, setActiveIncident] = useState<IncidentRecord | null>(null);
  const [activeWhyId, setActiveWhyId] = useState<string | null>(null);
  const [highlightedEventIds, setHighlightedEventIds] = useState<string[]>([]);

  const [title, setTitle] = useState("");
  const [severity, setSeverity] = useState<Severity>("SEV1");
  const [serviceName, setServiceName] = useState("");
  const [incidentDate, setIncidentDate] = useState("2026-12-28");
  const [defaultTz, setDefaultTz] = useState("UTC");
  const [transcript, setTranscript] = useState("");

  const [loadingInit, setLoadingInit] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [liveSteps, setLiveSteps] = useState<PipelineStep[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadSeedIntoForm = useCallback((seed: SeedIncident) => {
    setTitle(seed.title);
    setSeverity(seed.severity);
    setServiceName(seed.service_name);
    setIncidentDate(seed.incident_date);
    setDefaultTz(seed.default_timezone);
    setTranscript(seed.raw_transcript);
    setErrorMsg(null);
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const [seedList, incList] = await Promise.all([
          fetchSeeds(),
          fetchIncidents(20),
        ]);
        if (!active) return;
        setSeeds(seedList);
        setHistory(incList.items);
        if (seedList.length > 0) {
          loadSeedIntoForm(seedList[0]);
        }
        if (incList.items.length > 0) {
          setActiveIncident(incList.items[0]);
          setLiveSteps(incList.items[0].pipeline_log);
        }
      } catch (err) {
        if (!active) return;
        setErrorMsg(err instanceof Error ? err.message : "Failed to load workspace data.");
      } finally {
        if (active) setLoadingInit(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [loadSeedIntoForm]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    if (transcript.trim().length < 20) {
      setErrorMsg("Paste at least one timestamped incident log or Slack excerpt (20+ characters).");
      return;
    }

    setAnalyzing(true);
    setLiveSteps([]);
    setActiveWhyId(null);
    setHighlightedEventIds([]);

    try {
      const record = await streamAnalyzeIncident(
        {
          title: title.trim(),
          severity,
          service_name: serviceName.trim(),
          incident_date: incidentDate,
          default_timezone: defaultTz,
          raw_transcript: transcript,
        },
        {
          onStep: (step) => {
            setLiveSteps((prev) => [...prev, step]);
          },
          onPaused: (step) => {
            setLiveSteps((prev) => [...prev, step]);
          },
          onCompleted: (rec) => {
            setActiveIncident(rec);
            setLiveSteps(rec.pipeline_log);
            setHistory((prev) => [rec, ...prev.filter((i) => i.id !== rec.id)]);
            setStatusMsg("Analysis complete. Paused at Engineering Lead approval gate.");
          },
        },
      );
      if (record.whys.length > 0) {
        setActiveWhyId(record.whys[0].id);
        setHighlightedEventIds(record.whys[0].supporting_event_ids);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Pipeline failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSelectWhy = (node: WhyNode) => {
    setActiveWhyId(node.id);
    setHighlightedEventIds(node.supporting_event_ids);
    if (node.supporting_event_ids.length > 0) {
      const target = document.getElementById(`event-row-${node.supporting_event_ids[0]}`);
      target?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  };

  const handleEventClick = (eventId: string) => {
    if (!activeIncident) return;
    const matchWhy = activeIncident.whys.find((w) =>
      w.supporting_event_ids.includes(eventId),
    );
    if (matchWhy) {
      setActiveWhyId(matchWhy.id);
      setHighlightedEventIds(matchWhy.supporting_event_ids);
    } else {
      setActiveWhyId(null);
      setHighlightedEventIds([eventId]);
    }
  };

  const handleUpdateWhy = async (
    whyId: string,
    action: "UPDATE" | "REMOVE",
    statement?: string,
    supportingEventIds?: string[],
  ) => {
    if (!activeIncident) return;
    setErrorMsg(null);
    const updated = await updateWhy(activeIncident.id, {
      why_id: whyId,
      action,
      statement,
      supporting_event_ids: supportingEventIds,
    });
    setActiveIncident(updated);
    setHistory((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
    if (action === "REMOVE" && activeWhyId === whyId) {
      setActiveWhyId(null);
      setHighlightedEventIds([]);
    } else if (action === "UPDATE") {
      const node = updated.whys.find((w) => w.id === whyId);
      if (node) {
        setHighlightedEventIds(node.supporting_event_ids);
      }
    }
  };

  const handleResolveBlame = async (
    findingId: string,
    action: "REWRITE" | "ACKNOWLEDGE" | "REOPEN",
    customRewrite?: string,
  ) => {
    if (!activeIncident) return;
    setErrorMsg(null);
    const updated = await updateBlame(activeIncident.id, {
      finding_id: findingId,
      action,
      custom_rewrite: customRewrite,
    });
    setActiveIncident(updated);
    setHistory((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
  };

  const handleReview = async (
    decision: "APPROVE" | "REJECT",
    reviewerName: string,
    note: string,
  ) => {
    if (!activeIncident) return;
    const updated = await submitReview(activeIncident.id, {
      decision,
      reviewer_name: reviewerName,
      note: note || undefined,
    });
    setActiveIncident(updated);
    setLiveSteps(updated.pipeline_log);
    setHistory((prev) => prev.map((i) => (i.id === updated.id ? updated : i)));
    setStatusMsg(
      decision === "APPROVE"
        ? "Report approved and locked for A4 print and Markdown export."
        : "Report returned for revision.",
    );
  };

  const handleDeleteIncident = async (id: string) => {
    setErrorMsg(null);
    try {
      await deleteIncident(id);
      const remaining = history.filter((i) => i.id !== id);
      setHistory(remaining);
      if (activeIncident?.id === id) {
        setActiveIncident(remaining[0] ?? null);
        setLiveSteps(remaining[0]?.pipeline_log ?? []);
        setActiveWhyId(null);
        setHighlightedEventIds([]);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete report.");
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-8">
      {/* Editorial header */}
      <section className="max-w-3xl">
        <h1 className="font-serif text-3xl sm:text-4xl font-semibold tracking-tight text-ink leading-tight">
          Evidence-grounded blameless postmortems
        </h1>
        <p className="mt-3 text-base text-stone leading-relaxed max-w-[68ch]">
          Paste mixed Slack excerpts, alert notifications, and deploy logs. Normalize timestamps to UTC, verify each 5-Whys causal link against real events, rewrite blame language into systemic findings, and approve the A4 report.
        </p>
      </section>

      {/* Intake form */}
      <section
        aria-label="Incident transcript intake"
        className="bg-card border border-rule rounded-lg p-4 sm:p-6"
      >
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3 pb-4 border-b border-rule">
          <h2 className="font-serif text-lg font-semibold text-ink">
            Incident intake
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-stone">Load sample:</span>
            {seeds.map((seed) => (
              <button
                key={seed.slug}
                type="button"
                className="ui-btn ui-btn-secondary text-xs py-1.5 px-2.5"
                onClick={() => loadSeedIntoForm(seed)}
              >
                {seed.service_name} ({seed.severity})
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleAnalyze} className="mt-4 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
            <label className="md:col-span-5 block text-xs font-medium text-stone">
              Incident title
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Checkout 504 Cascade After Connection Pool Exhaustion"
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-3 py-2 text-sm text-ink"
              />
            </label>
            <label className="md:col-span-2 block text-xs font-medium text-stone">
              Severity
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value as Severity)}
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-2.5 py-2 text-sm text-ink"
              >
                <option value="SEV1">SEV1</option>
                <option value="SEV2">SEV2</option>
                <option value="SEV3">SEV3</option>
                <option value="SEV4">SEV4</option>
              </select>
            </label>
            <label className="md:col-span-2 block text-xs font-medium text-stone">
              Service
              <input
                type="text"
                required
                value={serviceName}
                onChange={(e) => setServiceName(e.target.value)}
                placeholder="checkout-api"
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-3 py-2 text-sm text-ink font-mono"
              />
            </label>
            <label className="md:col-span-2 block text-xs font-medium text-stone">
              Incident date
              <input
                type="date"
                required
                value={incidentDate}
                onChange={(e) => setIncidentDate(e.target.value)}
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-2.5 py-2 text-sm text-ink font-mono tabular-nums"
              />
            </label>
            <label className="md:col-span-1 block text-xs font-medium text-stone">
              Default TZ
              <input
                type="text"
                value={defaultTz}
                onChange={(e) => setDefaultTz(e.target.value.toUpperCase())}
                placeholder="UTC"
                className="mt-1 w-full rounded-md border border-rule-strong bg-paper px-2.5 py-2 text-sm text-ink font-mono"
              />
            </label>
          </div>

          <label className="block text-xs font-medium text-stone">
            <span className="flex items-center justify-between gap-2">
              <span>Raw incident transcript (Slack, alerts, deploy notices, logs)</span>
              <span className="font-mono tabular-nums text-[11px] text-stone">
                {transcript.length.toLocaleString()} / {MAX_CHARS.toLocaleString()} chars
              </span>
            </span>
            <textarea
              required
              rows={8}
              maxLength={MAX_CHARS}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder="[14:02 EET] deploy-bot: Deployed checkout-api v2.18.4..."
              className="mt-1.5 w-full rounded-md border border-rule-strong bg-paper px-3 py-2.5 text-xs sm:text-[13px] leading-relaxed font-mono text-ink"
            />
          </label>

          {errorMsg && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-terracotta/30 bg-terracotta-bg px-3.5 py-2.5 text-xs text-terracotta"
            >
              <WarningCircle size={16} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          )}

          {statusMsg && !errorMsg && (
            <div className="flex items-start gap-2 rounded-md border border-pine/25 bg-pine-bg px-3.5 py-2.5 text-xs text-pine">
              <CheckCircle size={16} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
              <span>{statusMsg}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <span className="text-xs text-stone">
              Runs deterministically locally with optional LLM summary refinement.
            </span>
            <button
              type="submit"
              disabled={analyzing || loadingInit}
              className="ui-btn ui-btn-primary"
            >
              <Play size={14} weight="fill" aria-hidden="true" />
              <span>{analyzing ? "Running LangGraph..." : "Analyze incident"}</span>
            </button>
          </div>
        </form>
      </section>

      {/* Live LangGraph execution ribbon */}
      {liveSteps.length > 0 && (
        <section
          aria-label="LangGraph pipeline progress"
          className="bg-paper border border-rule rounded-lg p-4"
        >
          <div className="flex items-center justify-between gap-2 mb-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-stone">
              LangGraph execution trace
            </h2>
            {activeIncident && (
              <span className={`ui-badge border ${statusBadgeStyle(activeIncident.status)}`}>
                {activeIncident.status}
              </span>
            )}
          </div>
          <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
            {liveSteps.map((step) => (
              <li
                key={`${step.node}-${step.status}`}
                className="rounded-md border border-rule bg-card px-3 py-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink truncate">
                    {step.status === "PAUSED" ? (
                      <PauseCircle size={14} className="text-slate-blue shrink-0" aria-hidden="true" />
                    ) : (
                      <CheckCircle size={14} className="text-pine shrink-0" aria-hidden="true" />
                    )}
                    <span className="truncate font-mono text-[11px]">{step.node}</span>
                  </span>
                  <span className="font-mono tabular-nums text-[10px] text-stone shrink-0">
                    {step.duration_ms}ms
                  </span>
                </div>
                <p className="mt-1.5 text-[11px] text-stone leading-snug">
                  {step.summary}
                </p>
              </li>
            ))}
          </ol>
        </section>
      )}

      {/* Active incident report workbench */}
      {activeIncident ? (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 pt-2 border-t border-rule">
            <div>
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <span className="ui-badge bg-terracotta-bg text-terracotta border border-terracotta/30">
                  {activeIncident.severity}
                </span>
                <span className="ui-badge bg-card text-ink border border-rule font-mono">
                  {activeIncident.service_name}
                </span>
                <span className={`ui-badge border ${statusBadgeStyle(activeIncident.status)}`}>
                  {activeIncident.status}
                </span>
              </div>
              <h2 className="font-serif text-2xl sm:text-3xl font-semibold text-ink">
                {activeIncident.title}
              </h2>
              <p className="mt-1.5 text-sm text-stone max-w-[72ch]">
                {activeIncident.summary}
              </p>
            </div>
            <Link
              href={`/report/${encodeURIComponent(activeIncident.id)}`}
              className="ui-btn ui-btn-secondary self-start sm:self-auto"
            >
              <FileText size={15} aria-hidden="true" />
              <span>Export / Print A4</span>
            </Link>
          </div>

          <TimelineRibbon
            key={`tl-${activeIncident.id}`}
            timeline={activeIncident.timeline}
            metrics={activeIncident.metrics}
            highlightedEventIds={highlightedEventIds}
            onEventClick={handleEventClick}
          />

          <FiveWhysTree
            key={`why-${activeIncident.id}`}
            whys={activeIncident.whys}
            timeline={activeIncident.timeline}
            activeWhyId={activeWhyId}
            onSelectWhy={handleSelectWhy}
            onUpdateWhy={handleUpdateWhy}
          />

          <BlamelessBanner
            key={`blame-${activeIncident.id}`}
            findings={activeIncident.blame_findings}
            onResolve={handleResolveBlame}
          />

          {/* Compact action preview linking to full tracker */}
          <section className="bg-card border border-rule rounded-lg p-4 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-rule">
              <div>
                <h2 className="font-serif text-lg font-semibold text-ink">
                  Preventive action items
                </h2>
                <p className="text-sm text-stone mt-0.5">
                  {activeIncident.action_items.length} structured task
                  {activeIncident.action_items.length === 1 ? "" : "s"} across Prevent, Detect, and Mitigate.
                </p>
              </div>
              <Link href="/actions" className="ui-btn ui-btn-secondary text-xs">
                Manage all actions
              </Link>
            </div>
            <ul className="divide-y divide-rule mt-2">
              {activeIncident.action_items.map((act) => (
                <li
                  key={act.id}
                  className="py-3 flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 mb-1">
                      <span className="font-mono text-xs font-semibold text-stone">
                        {act.id}
                      </span>
                      <span className="ui-badge bg-tint text-ink border border-rule">
                        {act.category}
                      </span>
                      <span className="ui-badge bg-card text-ink border border-rule font-mono">
                        {act.priority}
                      </span>
                      <span className="ui-badge bg-card text-stone border border-rule font-mono">
                        {act.due_days}d
                      </span>
                    </div>
                    <p className="text-sm text-ink">{act.title}</p>
                    {act.quality_warning && (
                      <p className="mt-1 inline-flex items-start gap-1 text-xs text-amber">
                        <Warning size={13} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
                        <span>{act.quality_warning}</span>
                      </p>
                    )}
                  </div>
                  <span className="text-xs text-stone whitespace-nowrap shrink-0">
                    {act.owner_role}
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <SignOffGate key={`gate-${activeIncident.id}`} incident={activeIncident} onReview={handleReview} />
        </div>
      ) : (
        !loadingInit && (
          <section className="bg-card border border-rule rounded-lg p-8 text-center">
            <Clock size={24} className="mx-auto text-stone mb-2" aria-hidden="true" />
            <p className="text-sm text-ink font-medium">No incident report generated yet</p>
            <p className="text-xs text-stone mt-1">
              Select a sample incident above or paste your own transcript, then run Analyze incident.
            </p>
          </section>
        )
      )}

      {/* Workspace history */}
      {history.length > 0 && (
        <section aria-label="Saved incident reports" className="pt-4 border-t border-rule">
          <h2 className="font-serif text-lg font-semibold text-ink mb-3">
            Saved reports in this workspace
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {history.map((inc) => (
              <div
                key={inc.id}
                className={`rounded-lg border p-3.5 flex items-start justify-between gap-3 transition-colors ${
                  activeIncident?.id === inc.id
                    ? "border-slate-blue bg-slate-blue-bg/30"
                    : "border-rule bg-card hover:border-rule-strong"
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    setActiveIncident(inc);
                    setLiveSteps(inc.pipeline_log);
                    setActiveWhyId(null);
                    setHighlightedEventIds([]);
                  }}
                  className="text-left min-w-0 flex-1 cursor-pointer"
                >
                  <div className="flex flex-wrap items-center gap-1.5 mb-1">
                    <span className="font-mono text-[11px] font-semibold text-terracotta">
                      {inc.severity}
                    </span>
                    <span className={`ui-badge border ${statusBadgeStyle(inc.status)}`}>
                      {inc.status}
                    </span>
                    <span className="font-mono tabular-nums text-[11px] text-stone">
                      MTTR {formatMinutes(inc.metrics.mttr_minutes)}
                    </span>
                  </div>
                  <p className="text-sm font-medium text-ink truncate">{inc.title}</p>
                  <p className="text-xs text-stone mt-0.5 font-mono">{inc.service_name}</p>
                </button>
                <button
                  type="button"
                  aria-label={`Delete ${inc.title}`}
                  onClick={() => handleDeleteIncident(inc.id)}
                  className="ui-btn ui-btn-danger py-1.5 px-2 text-xs"
                >
                  <Trash size={14} aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
