"use client";

import { Clock, Warning } from "@phosphor-icons/react";
import { formatMinutes } from "@/lib/api";
import type { ReliabilityMetrics, TimelineEvent } from "@/lib/types";

interface TimelineRibbonProps {
  timeline: TimelineEvent[];
  metrics: ReliabilityMetrics;
  highlightedEventIds: string[];
  onEventClick?: (eventId: string) => void;
}

const MILESTONE_ORDER: Array<"TRIGGER" | "DETECTED" | "MITIGATED" | "RESOLVED"> = [
  "TRIGGER",
  "DETECTED",
  "MITIGATED",
  "RESOLVED",
];

function milestoneColor(m: string | null): string {
  switch (m) {
    case "TRIGGER":
      return "bg-terracotta-bg text-terracotta border-terracotta/30";
    case "DETECTED":
      return "bg-amber-bg text-amber border-amber/30";
    case "MITIGATED":
      return "bg-slate-blue-bg text-slate-blue border-slate-blue/30";
    case "RESOLVED":
      return "bg-pine-bg text-pine border-pine/30";
    default:
      return "bg-tint text-stone border-rule";
  }
}

export function TimelineRibbon({
  timeline,
  metrics,
  highlightedEventIds,
  onEventClick,
}: TimelineRibbonProps) {
  const milestoneMap = new Map<string, TimelineEvent>();
  for (const ev of timeline) {
    if (ev.milestone && !milestoneMap.has(ev.milestone)) {
      milestoneMap.set(ev.milestone, ev);
    }
  }

  return (
    <section
      aria-label="Normalized UTC timeline"
      className="bg-card border border-rule rounded-lg p-4 sm:p-6"
    >
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pb-5 border-b border-rule">
        <div>
          <h2 className="font-serif text-xl font-semibold text-ink">
            Normalized UTC timeline
          </h2>
          <p className="text-sm text-stone mt-1">
            {metrics.total_events} event{metrics.total_events === 1 ? "" : "s"} sorted strictly by UTC epoch.
            {metrics.assumed_tz_count > 0
              ? ` ${metrics.assumed_tz_count} defaulted to incident timezone.`
              : " All timestamps carried explicit timezone offsets."}
          </p>
        </div>

        <dl className="grid grid-cols-3 gap-3 sm:gap-5 shrink-0">
          <div className="bg-paper border border-rule rounded-md px-3 py-2">
            <dt className="text-[11px] font-medium uppercase tracking-wider text-stone">
              MTTD
            </dt>
            <dd className="font-mono tabular-nums text-lg font-semibold text-ink mt-0.5">
              {formatMinutes(metrics.mttd_minutes)}
            </dd>
          </div>
          <div className="bg-paper border border-rule rounded-md px-3 py-2">
            <dt className="text-[11px] font-medium uppercase tracking-wider text-stone">
              MTTM
            </dt>
            <dd className="font-mono tabular-nums text-lg font-semibold text-ink mt-0.5">
              {formatMinutes(metrics.mttm_minutes)}
            </dd>
          </div>
          <div className="bg-paper border border-rule rounded-md px-3 py-2">
            <dt className="text-[11px] font-medium uppercase tracking-wider text-stone">
              MTTR
            </dt>
            <dd className="font-mono tabular-nums text-lg font-semibold text-terracotta mt-0.5">
              {formatMinutes(metrics.mttr_minutes)}
            </dd>
          </div>
        </dl>
      </div>

      {/* Horizontal chronological ribbon */}
      <div className="py-5 border-b border-rule">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {MILESTONE_ORDER.map((m, idx) => {
            const ev = milestoneMap.get(m);
            const active = ev ? highlightedEventIds.includes(ev.id) : false;
            return (
              <div
                key={m}
                className={`relative rounded-md border px-3.5 py-2.5 transition-colors ${
                  active
                    ? "border-slate-blue bg-slate-blue-bg/60"
                    : "border-rule bg-paper"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className={`ui-badge border ${milestoneColor(m)}`}>
                    {m}
                  </span>
                  {idx < MILESTONE_ORDER.length - 1 && (
                    <span className="hidden lg:inline text-xs font-mono text-stone" aria-hidden="true">
                      &rarr;
                    </span>
                  )}
                </div>
                <div className="font-mono tabular-nums text-xs text-ink mt-2">
                  {ev ? ev.timestamp_utc.replace("T", " ").replace("Z", " UTC") : "Not detected"}
                </div>
                {ev && (
                  <p className="text-xs text-stone mt-1 truncate" title={ev.message}>
                    [{ev.id}] {ev.actor}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {metrics.warnings.length > 0 && (
        <div className="mt-4 bg-amber-bg border border-amber/25 rounded-md px-3.5 py-2.5 space-y-1">
          {metrics.warnings.map((warning) => (
            <div key={warning} className="flex items-start gap-2 text-xs text-amber">
              <Warning size={14} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
              <span>{warning}</span>
            </div>
          ))}
        </div>
      )}

      {/* Detailed UTC event ledger */}
      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-left border-collapse min-w-[600px]">
          <thead>
            <tr className="border-b border-rule text-[11px] uppercase tracking-wider text-stone">
              <th className="py-2 pr-3 font-medium">ID</th>
              <th className="py-2 pr-3 font-medium">UTC</th>
              <th className="py-2 pr-3 font-medium">Source TZ</th>
              <th className="py-2 pr-3 font-medium">Actor</th>
              <th className="py-2 font-medium">Event log line</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rule text-xs">
            {timeline.map((ev) => {
              const isHighlighted = highlightedEventIds.includes(ev.id);
              return (
                <tr
                  key={ev.id}
                  id={`event-row-${ev.id}`}
                  onClick={() => onEventClick?.(ev.id)}
                  className={`transition-colors ${
                    onEventClick ? "cursor-pointer" : ""
                  } ${
                    isHighlighted
                      ? "bg-slate-blue-bg"
                      : "hover:bg-tint/60"
                  }`}
                >
                  <td className="py-2.5 pr-3 align-top">
                    <span
                      className={`font-mono tabular-nums font-semibold ${
                        isHighlighted ? "text-slate-blue" : "text-ink"
                      }`}
                    >
                      {ev.id}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 align-top font-mono tabular-nums text-ink whitespace-nowrap">
                    {ev.timestamp_utc.slice(11, 19)}Z
                  </td>
                  <td className="py-2.5 pr-3 align-top whitespace-nowrap">
                    <span className="inline-flex items-center gap-1 font-mono text-stone">
                      <Clock size={12} aria-hidden="true" />
                      {ev.source_timezone}
                      {ev.tz_assumed ? "*" : ""}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 align-top font-mono text-stone whitespace-nowrap">
                    {ev.actor}
                  </td>
                  <td className="py-2.5 align-top text-ink leading-relaxed">
                    {ev.milestone && (
                      <span className={`ui-badge border mr-2 ${milestoneColor(ev.milestone)}`}>
                        {ev.milestone}
                      </span>
                    )}
                    <span>{ev.message}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
