"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  CheckSquare,
  DownloadSimple,
  PencilSimple,
  Warning,
  WarningCircle,
} from "@phosphor-icons/react";
import { downloadActionsCsv, fetchActions, updateActionItem } from "@/lib/api";
import type { ActionCategory, ActionItem, ActionPriority, ActionStatus } from "@/lib/types";

export default function ActionsPage() {
  const [items, setItems] = useState<ActionItem[]>([]);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftOwner, setDraftOwner] = useState("");
  const [draftDue, setDraftDue] = useState<7 | 14 | 30>(14);

  const load = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchActions({
        category: categoryFilter || undefined,
        priority: priorityFilter || undefined,
        status: statusFilter || undefined,
      });
      setItems(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load action items.");
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, priorityFilter, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleToggleStatus = async (item: ActionItem) => {
    if (!item.incident_id) return;
    const nextStatus: ActionStatus =
      item.status === "OPEN" ? "IN_PROGRESS" : item.status === "IN_PROGRESS" ? "DONE" : "OPEN";
    try {
      await updateActionItem(item.incident_id, item.id, { status: nextStatus });
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update action status.");
    }
  };

  const handleSaveEdit = async (item: ActionItem) => {
    if (!item.incident_id) return;
    try {
      await updateActionItem(item.incident_id, item.id, {
        title: draftTitle,
        owner_role: draftOwner,
        due_days: draftDue,
      });
      setEditingKey(null);
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save action changes.");
    }
  };

  const handleExportCsv = async () => {
    setErrorMsg(null);
    try {
      await downloadActionsCsv({
        category: categoryFilter || undefined,
        priority: priorityFilter || undefined,
        status: statusFilter || undefined,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "CSV export failed.");
    }
  };

  const warningCount = items.filter((i) => Boolean(i.quality_warning)).length;
  const doneCount = items.filter((i) => i.status === "DONE").length;

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink tracking-tight">
            Preventive action tracker
          </h1>
          <p className="mt-2 text-sm text-stone max-w-[65ch]">
            Audit concrete Prevent, Detect, and Mitigate work across postmortems. Vague stubs are flagged automatically until replaced with verifiable deliverables.
          </p>
        </div>
        <button
          type="button"
          className="ui-btn ui-btn-secondary self-start sm:self-auto"
          onClick={handleExportCsv}
          disabled={items.length === 0}
        >
          <DownloadSimple size={15} aria-hidden="true" />
          <span>Export CSV</span>
        </button>
      </div>

      {/* Filters */}
      <section className="bg-card border border-rule rounded-lg p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs font-medium text-stone flex items-center gap-1.5">
            <span>Category</span>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value as "" | ActionCategory)}
              className="rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
            >
              <option value="">All</option>
              <option value="PREVENT">PREVENT</option>
              <option value="DETECT">DETECT</option>
              <option value="MITIGATE">MITIGATE</option>
            </select>
          </label>
          <label className="text-xs font-medium text-stone flex items-center gap-1.5">
            <span>Priority</span>
            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value as "" | ActionPriority)}
              className="rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
            >
              <option value="">All</option>
              <option value="P0">P0</option>
              <option value="P1">P1</option>
              <option value="P2">P2</option>
            </select>
          </label>
          <label className="text-xs font-medium text-stone flex items-center gap-1.5">
            <span>Status</span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as "" | ActionStatus)}
              className="rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
            >
              <option value="">All</option>
              <option value="OPEN">OPEN</option>
              <option value="IN_PROGRESS">IN_PROGRESS</option>
              <option value="DONE">DONE</option>
            </select>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-stone font-mono tabular-nums">
          <span>{items.length} total</span>
          <span>/</span>
          <span className="text-pine">{doneCount} done</span>
          {warningCount > 0 && (
            <>
              <span>/</span>
              <span className="text-amber">{warningCount} vague warning{warningCount === 1 ? "" : "s"}</span>
            </>
          )}
        </div>
      </section>

      {errorMsg && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-terracotta/30 bg-terracotta-bg px-3.5 py-2.5 text-xs text-terracotta"
        >
          <WarningCircle size={16} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      {loading ? (
        <div className="bg-card border border-rule rounded-lg p-8 text-center text-sm text-stone">
          Loading preventive actions...
        </div>
      ) : items.length === 0 ? (
        <div className="bg-card border border-rule rounded-lg p-10 text-center space-y-3">
          <CheckSquare size={26} className="mx-auto text-stone" aria-hidden="true" />
          <p className="text-sm font-medium text-ink">No matching action items</p>
          <p className="text-xs text-stone">
            Analyze an incident in the Studio or relax the filters above.
          </p>
          <Link href="/" className="ui-btn ui-btn-primary text-xs">
            Go to Studio
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Mobile / tablet card layout (zero horizontal overflow below 1024px) */}
          <ul className="lg:hidden space-y-3">
            {items.map((item) => {
              const rowKey = `${item.incident_id}-${item.id}`;
              const isEditing = editingKey === rowKey;
              return (
                <li
                  key={`card-${rowKey}`}
                  className="bg-card border border-rule rounded-lg p-4 space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleToggleStatus(item)}
                        className={`ui-badge border cursor-pointer ${
                          item.status === "DONE"
                            ? "bg-pine-bg text-pine border-pine/25"
                            : item.status === "IN_PROGRESS"
                              ? "bg-slate-blue-bg text-slate-blue border-slate-blue/25"
                              : "bg-card text-stone border-rule-strong"
                        }`}
                      >
                        {item.status}
                      </button>
                      <span className="ui-badge bg-tint text-ink border border-rule">
                        {item.category}
                      </span>
                      <span className="font-mono tabular-nums text-xs font-semibold text-ink">
                        {item.priority}
                      </span>
                    </div>
                    <span className="font-mono tabular-nums text-xs text-stone">
                      {item.due_days}d
                    </span>
                  </div>

                  {isEditing ? (
                    <div className="space-y-2">
                      <input
                        type="text"
                        value={draftTitle}
                        onChange={(e) => setDraftTitle(e.target.value)}
                        className="w-full rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
                      />
                      <input
                        type="text"
                        value={draftOwner}
                        onChange={(e) => setDraftOwner(e.target.value)}
                        className="w-full rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
                        placeholder="Owner role"
                      />
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          value={draftDue}
                          onChange={(e) => setDraftDue(Number(e.target.value) as 7 | 14 | 30)}
                          className="rounded-md border border-rule-strong bg-paper px-2 py-1.5 text-xs text-ink"
                        >
                          <option value={7}>7 days</option>
                          <option value={14}>14 days</option>
                          <option value={30}>30 days</option>
                        </select>
                        <button
                          type="button"
                          className="ui-btn ui-btn-pine text-xs py-1 px-2.5"
                          onClick={() => handleSaveEdit(item)}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          className="ui-btn ui-btn-secondary text-xs py-1 px-2.5"
                          onClick={() => setEditingKey(null)}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <p
                        className={`text-sm leading-snug ${
                          item.status === "DONE" ? "line-through text-stone" : "text-ink"
                        }`}
                      >
                        {item.title}
                      </p>
                      {item.incident_id && (
                        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-stone">
                          <span className="font-mono font-semibold">{item.id}</span>
                          {item.incident_severity && (
                            <span className="font-mono text-terracotta">{item.incident_severity}</span>
                          )}
                          <Link
                            href={`/report/${encodeURIComponent(item.incident_id)}`}
                            className="text-slate-blue hover:underline break-words"
                          >
                            {item.incident_title}
                          </Link>
                        </div>
                      )}
                      {item.quality_warning && (
                        <p className="flex items-start gap-1 text-xs text-amber">
                          <Warning size={13} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
                          <span>{item.quality_warning}</span>
                        </p>
                      )}
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <span className="text-xs text-stone">{item.owner_role}</span>
                        <button
                          type="button"
                          className="ui-btn ui-btn-secondary text-xs py-1 px-2.5"
                          onClick={() => {
                            setEditingKey(rowKey);
                            setDraftTitle(item.title);
                            setDraftOwner(item.owner_role);
                            setDraftDue(item.due_days);
                          }}
                        >
                          <PencilSimple size={13} aria-hidden="true" />
                          <span>Edit<span className="sr-only"> {item.id}</span></span>
                        </button>
                      </div>
                    </>
                  )}
                </li>
              );
            })}
          </ul>

          {/* Desktop table layout */}
          <div className="hidden lg:block bg-card border border-rule rounded-lg overflow-hidden">
          <div className="overflow-x-auto w-full">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-paper border-b border-rule text-[11px] uppercase tracking-wider text-stone">
                  <th className="py-2.5 px-4 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Category</th>
                  <th className="py-2.5 px-3 font-medium">Priority</th>
                  <th className="py-2.5 px-3 font-medium">Action deliverable</th>
                  <th className="py-2.5 px-3 font-medium">Owner role</th>
                  <th className="py-2.5 px-3 font-medium">Due</th>
                  <th className="py-2.5 px-4 font-medium text-right">Edit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule text-sm">
                {items.map((item) => {
                  const rowKey = `${item.incident_id}-${item.id}`;
                  const isEditing = editingKey === rowKey;
                  return (
                    <tr key={rowKey} className="align-top hover:bg-tint/40 transition-colors">
                      <td className="py-3 px-4">
                        <button
                          type="button"
                          onClick={() => handleToggleStatus(item)}
                          className={`ui-badge border cursor-pointer ${
                            item.status === "DONE"
                              ? "bg-pine-bg text-pine border-pine/25"
                              : item.status === "IN_PROGRESS"
                                ? "bg-slate-blue-bg text-slate-blue border-slate-blue/25"
                                : "bg-card text-stone border-rule-strong"
                          }`}
                        >
                          {item.status}
                        </button>
                      </td>
                      <td className="py-3 px-3">
                        <span className="ui-badge bg-tint text-ink border border-rule">
                          {item.category}
                        </span>
                      </td>
                      <td className="py-3 px-3 font-mono tabular-nums text-xs font-semibold text-ink">
                        {item.priority}
                      </td>
                      <td className="py-3 px-3 min-w-[260px]">
                        {isEditing ? (
                          <div className="space-y-2">
                            <input
                              type="text"
                              value={draftTitle}
                              onChange={(e) => setDraftTitle(e.target.value)}
                              className="w-full rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
                            />
                            <div className="flex flex-wrap gap-2">
                              <input
                                type="text"
                                value={draftOwner}
                                onChange={(e) => setDraftOwner(e.target.value)}
                                className="rounded-md border border-rule-strong bg-paper px-2.5 py-1.5 text-xs text-ink"
                                placeholder="Owner role"
                              />
                              <select
                                value={draftDue}
                                onChange={(e) => setDraftDue(Number(e.target.value) as 7 | 14 | 30)}
                                className="rounded-md border border-rule-strong bg-paper px-2 py-1.5 text-xs text-ink"
                              >
                                <option value={7}>7 days</option>
                                <option value={14}>14 days</option>
                                <option value={30}>30 days</option>
                              </select>
                              <button
                                type="button"
                                className="ui-btn ui-btn-pine text-xs py-1 px-2.5"
                                onClick={() => handleSaveEdit(item)}
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                className="ui-btn ui-btn-secondary text-xs py-1 px-2.5"
                                onClick={() => setEditingKey(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <>
                            <p
                              className={`text-sm ${
                                item.status === "DONE" ? "line-through text-stone" : "text-ink"
                              }`}
                            >
                              {item.title}
                            </p>
                            {item.incident_id && (
                              <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-stone">
                                <span className="font-mono font-semibold">{item.id}</span>
                                {item.incident_severity && (
                                  <span className="font-mono text-terracotta">{item.incident_severity}</span>
                                )}
                                <Link
                                  href={`/report/${encodeURIComponent(item.incident_id)}`}
                                  className="text-slate-blue hover:underline"
                                >
                                  {item.incident_title}
                                </Link>
                              </div>
                            )}
                            {item.quality_warning && (
                              <p className="mt-1 flex items-start gap-1 text-xs text-amber">
                                <Warning size={13} weight="bold" className="shrink-0 mt-0.5" aria-hidden="true" />
                                <span>{item.quality_warning}</span>
                              </p>
                            )}
                          </>
                        )}
                      </td>
                      <td className="py-3 px-3 text-xs text-stone whitespace-nowrap">
                        {item.owner_role}
                      </td>
                      <td className="py-3 px-3 font-mono tabular-nums text-xs text-ink whitespace-nowrap">
                        {item.due_days}d
                      </td>
                      <td className="py-3 px-4 text-right">
                        {!isEditing && (
                          <button
                            type="button"
                            className="ui-btn ui-btn-secondary text-xs py-1 px-2.5"
                            onClick={() => {
                              setEditingKey(rowKey);
                              setDraftTitle(item.title);
                              setDraftOwner(item.owner_role);
                              setDraftDue(item.due_days);
                            }}
                          >
                            <PencilSimple size={13} aria-hidden="true" />
                            <span>Edit<span className="sr-only"> {item.id}</span></span>
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </div>
        </div>
      )}
    </div>
  );
}
