"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Check,
  Copy,
  DownloadSimple,
  Printer,
  WarningCircle,
} from "@phosphor-icons/react";
import { fetchIncident, fetchIncidentMarkdown, formatMinutes } from "@/lib/api";
import type { IncidentRecord } from "@/lib/types";

export default function ReportPage() {
  const params = useParams<{ id: string }>();
  const incidentId = params?.id ?? "";
  const [incident, setIncident] = useState<IncidentRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [cachedMarkdown, setCachedMarkdown] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!incidentId) return;
    let active = true;
    async function load() {
      try {
        const rec = await fetchIncident(incidentId);
        if (active) setIncident(rec);
      } catch (err) {
        if (active) {
          setLoadError(err instanceof Error ? err.message : "Failed to load postmortem report.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [incidentId]);

  const getMarkdown = async (): Promise<string> => {
    if (cachedMarkdown !== null) return cachedMarkdown;
    if (!incident) throw new Error("Report is not loaded.");
    const md = await fetchIncidentMarkdown(incident.id);
    setCachedMarkdown(md);
    return md;
  };

  const handleCopyMarkdown = async () => {
    if (!incident) return;
    setActionError(null);
    try {
      const md = await getMarkdown();
      await navigator.clipboard.writeText(md);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to copy Markdown to clipboard.");
    }
  };

  const handleDownloadMarkdown = async () => {
    if (!incident) return;
    setActionError(null);
    try {
      const md = await getMarkdown();
      const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${incident.id}.md`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to download Markdown.");
    }
  };

  if (loading) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-16 text-center text-sm text-stone">
        Preparing A4 postmortem report...
      </div>
    );
  }

  if (loadError || !incident) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16">
        <div className="bg-card border border-rule rounded-lg p-6">
          <div className="flex items-center gap-2 text-terracotta font-medium mb-2">
            <WarningCircle size={18} weight="bold" aria-hidden="true" />
            <span>{loadError || "Report not found"}</span>
          </div>
          <Link href="/" className="ui-btn ui-btn-secondary mt-3 text-xs">
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Back to Studio</span>
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8">
      {/* Action bar (hidden when printing) */}
      <div className="no-print space-y-3 mb-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="ui-btn ui-btn-secondary text-xs">
          <ArrowLeft size={14} aria-hidden="true" />
          <span>Back to Studio</span>
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="ui-btn ui-btn-secondary text-xs"
            onClick={handleCopyMarkdown}
          >
            {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
            <span>{copied ? "Copied .md" : "Copy Markdown"}</span>
          </button>
          <button
            type="button"
            className="ui-btn ui-btn-secondary text-xs"
            onClick={handleDownloadMarkdown}
          >
            <DownloadSimple size={14} aria-hidden="true" />
            <span>Download .md</span>
          </button>
          <button
            type="button"
            className="ui-btn ui-btn-primary text-xs"
            onClick={() => window.print()}
          >
            <Printer size={14} aria-hidden="true" />
            <span>Print / Save PDF</span>
          </button>
        </div>
        </div>
        {actionError && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-md border border-terracotta/30 bg-terracotta-bg px-3 py-2 text-xs text-terracotta"
          >
            <WarningCircle size={15} weight="bold" className="shrink-0" aria-hidden="true" />
            <span>{actionError}</span>
          </div>
        )}
      </div>

      {/* Printable A4 sheet */}
      <article className="print-sheet bg-card border border-rule rounded-lg p-6 sm:p-10 space-y-8">
        <header className="pb-6 border-b border-rule-strong">
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <span className="ui-badge bg-terracotta-bg text-terracotta border border-terracotta/30">
              {incident.severity}
            </span>
            <span className="ui-badge bg-paper text-ink border border-rule font-mono">
              {incident.service_name}
            </span>
            <span className="ui-badge bg-paper text-stone border border-rule font-mono">
              {incident.incident_date}
            </span>
            <span
              className={`ui-badge border ${
                incident.status === "APPROVED"
                  ? "bg-pine-bg text-pine border-pine/25"
                  : "bg-slate-blue-bg text-slate-blue border-slate-blue/25"
              }`}
            >
              {incident.status}
            </span>
          </div>
          <h1 className="font-serif text-3xl sm:text-[34px] font-semibold text-ink leading-tight">
            {incident.title}
          </h1>
          <p className="mt-3 text-sm sm:text-[15px] leading-relaxed text-stone max-w-[70ch]">
            {incident.summary}
          </p>

          <dl className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="border border-rule rounded-md p-2.5 bg-paper">
              <dt className="text-[11px] uppercase tracking-wider text-stone">MTTD</dt>
              <dd className="font-mono tabular-nums text-lg font-semibold text-ink mt-0.5">
                {formatMinutes(incident.metrics.mttd_minutes)}
              </dd>
            </div>
            <div className="border border-rule rounded-md p-2.5 bg-paper">
              <dt className="text-[11px] uppercase tracking-wider text-stone">MTTM</dt>
              <dd className="font-mono tabular-nums text-lg font-semibold text-ink mt-0.5">
                {formatMinutes(incident.metrics.mttm_minutes)}
              </dd>
            </div>
            <div className="border border-rule rounded-md p-2.5 bg-paper">
              <dt className="text-[11px] uppercase tracking-wider text-stone">MTTR</dt>
              <dd className="font-mono tabular-nums text-lg font-semibold text-terracotta mt-0.5">
                {formatMinutes(incident.metrics.mttr_minutes)}
              </dd>
            </div>
            <div className="border border-rule rounded-md p-2.5 bg-paper">
              <dt className="text-[11px] uppercase tracking-wider text-stone">Events</dt>
              <dd className="font-mono tabular-nums text-lg font-semibold text-ink mt-0.5">
                {incident.metrics.total_events}
              </dd>
            </div>
          </dl>
        </header>

        <section className="print-avoid-break">
          <h2 className="font-serif text-xl font-semibold text-ink mb-3">
            Normalized UTC timeline
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-rule-strong text-[11px] uppercase tracking-wider text-stone">
                  <th className="py-2 pr-2 font-medium">ID</th>
                  <th className="py-2 pr-2 font-medium">UTC</th>
                  <th className="py-2 pr-2 font-medium">Milestone</th>
                  <th className="py-2 pr-2 font-medium">Actor</th>
                  <th className="py-2 font-medium">Message</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {incident.timeline.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2 pr-2 font-mono font-semibold text-ink align-top">
                      {ev.id}
                    </td>
                    <td className="py-2 pr-2 font-mono tabular-nums text-ink whitespace-nowrap align-top">
                      {ev.timestamp_utc.slice(11, 19)}Z
                    </td>
                    <td className="py-2 pr-2 font-mono text-stone whitespace-nowrap align-top">
                      {ev.milestone || ev.event_type}
                    </td>
                    <td className="py-2 pr-2 font-mono text-stone whitespace-nowrap align-top">
                      {ev.actor}
                    </td>
                    <td className="py-2 text-ink align-top leading-relaxed">
                      {ev.message}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h2 className="font-serif text-xl font-semibold text-ink mb-3">
            5-Whys causal tree
          </h2>
          <ol className="space-y-3">
            {incident.whys.map((node) => (
              <li
                key={node.id}
                className="print-avoid-break rounded-md border border-rule bg-paper p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-stone">
                    {node.label}
                  </span>
                  <span
                    className={`ui-badge border ${
                      node.evidence_status === "HYPOTHESIS_UNVERIFIED"
                        ? "bg-amber-bg text-amber border-amber/30"
                        : "bg-pine-bg text-pine border-pine/25"
                    }`}
                  >
                    {node.evidence_status}
                  </span>
                </div>
                <p className="mt-1.5 text-sm text-ink leading-relaxed">
                  {node.statement}
                </p>
                <p className="mt-1.5 font-mono text-[11px] text-stone">
                  Evidence IDs:{" "}
                  {node.supporting_event_ids.length > 0
                    ? node.supporting_event_ids.join(", ")
                    : "none attached"}
                </p>
              </li>
            ))}
          </ol>
        </section>

        {incident.blame_findings.length > 0 && (
          <section className="print-avoid-break">
            <h2 className="font-serif text-xl font-semibold text-ink mb-3">
              Blameless language audit
            </h2>
            <ul className="space-y-2.5 text-xs">
              {incident.blame_findings.map((bf) => (
                <li key={bf.id} className="rounded-md border border-rule bg-paper p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-ink">
                      {bf.id} ({bf.target_id})
                    </span>
                    <span className="font-mono text-pine">{bf.status}</span>
                  </div>
                  <p className="mt-1 text-stone">
                    Flagged phrase: <span className="text-ink">&quot;{bf.matched_phrase}&quot;</span>
                  </p>
                  <p className="mt-1 text-ink">
                    Systemic phrasing: {bf.suggested_rewrite}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section className="print-avoid-break">
          <h2 className="font-serif text-xl font-semibold text-ink mb-3">
            Preventive action items
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-rule-strong text-[11px] uppercase tracking-wider text-stone">
                  <th className="py-2 pr-2 font-medium">ID</th>
                  <th className="py-2 pr-2 font-medium">Category</th>
                  <th className="py-2 pr-2 font-medium">Priority</th>
                  <th className="py-2 pr-2 font-medium">Owner</th>
                  <th className="py-2 pr-2 font-medium">Due</th>
                  <th className="py-2 font-medium">Task</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {incident.action_items.map((act) => (
                  <tr key={act.id}>
                    <td className="py-2 pr-2 font-mono font-semibold text-ink align-top">
                      {act.id}
                    </td>
                    <td className="py-2 pr-2 font-mono text-stone align-top">
                      {act.category}
                    </td>
                    <td className="py-2 pr-2 font-mono text-ink align-top">
                      {act.priority}
                    </td>
                    <td className="py-2 pr-2 text-stone align-top">
                      {act.owner_role}
                    </td>
                    <td className="py-2 pr-2 font-mono tabular-nums text-ink align-top">
                      {act.due_days}d
                    </td>
                    <td className="py-2 text-ink align-top">
                      {act.title}
                      {act.quality_warning && (
                        <span className="block text-amber mt-0.5">
                          Warning: {act.quality_warning}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <footer className="print-avoid-break pt-5 border-t border-rule-strong text-xs text-stone flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            {incident.reviewer_name ? (
              <span>
                Reviewed by <strong className="text-ink">{incident.reviewer_name}</strong>
                {incident.approved_at ? ` at ${incident.approved_at}` : ""}
              </span>
            ) : (
              <span>Pending Engineering Lead sign-off</span>
            )}
          </div>
          <span className="font-mono">
            ID: {incident.id} | mode: {incident.llm_mode}
          </span>
        </footer>
      </article>
    </div>
  );
}
