import type {
  ActionItem,
  AnalyzePayload,
  IncidentRecord,
  PipelineStep,
  SeedIncident,
} from "./types";

const WORKSPACE_STORAGE_KEY = "postmortemgraph_workspace_id";

export function getWorkspaceId(): string {
  if (typeof window === "undefined") {
    return "default-sre-workspace";
  }
  const existing = window.localStorage.getItem(WORKSPACE_STORAGE_KEY);
  if (existing && /^[a-z0-9][a-z0-9_-]{3,63}$/.test(existing)) {
    return existing;
  }
  const randomSuffix = Math.random().toString(36).slice(2, 10);
  const generated = `sre-ws-${randomSuffix}`;
  window.localStorage.setItem(WORKSPACE_STORAGE_KEY, generated);
  return generated;
}

function buildHeaders(extra?: Record<string, string>): Record<string, string> {
  return {
    "X-Workspace-Id": getWorkspaceId(),
    ...extra,
  };
}

async function parseError(resp: Response): Promise<string> {
  try {
    const data = (await resp.json()) as { detail?: string };
    if (data.detail) {
      return data.detail;
    }
  } catch {
    // Fallback to status text below
  }
  return `Request failed (${resp.status}).`;
}

export async function fetchSeeds(): Promise<SeedIncident[]> {
  const resp = await fetch("/api/seeds", { headers: buildHeaders() });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as SeedIncident[];
}

export async function fetchIncidents(limit = 25): Promise<{ items: IncidentRecord[]; total: number }> {
  const resp = await fetch(`/api/incidents?limit=${limit}&offset=0`, {
    headers: buildHeaders(),
    cache: "no-store",
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as { items: IncidentRecord[]; total: number };
}

export async function fetchIncident(id: string): Promise<IncidentRecord> {
  const resp = await fetch(`/api/incidents/${encodeURIComponent(id)}`, {
    headers: buildHeaders(),
    cache: "no-store",
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as IncidentRecord;
}

export async function streamAnalyzeIncident(
  payload: AnalyzePayload,
  callbacks: {
    onStep?: (step: PipelineStep) => void;
    onPaused?: (step: PipelineStep) => void;
    onCompleted?: (record: IncidentRecord) => void;
    onError?: (message: string) => void;
  },
): Promise<IncidentRecord> {
  const resp = await fetch("/api/incidents/analyze/stream", {
    method: "POST",
    headers: buildHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });

  if (!resp.ok || !resp.body) {
    const message = await parseError(resp);
    callbacks.onError?.(message);
    throw new Error(message);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completedRecord: IncidentRecord | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      let eventName = "message";
      let dataLine = "";
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLine = line.slice(5).trim();
        }
      }
      if (!dataLine) {
        continue;
      }
      const parsed = JSON.parse(dataLine);
      if (eventName === "step") {
        callbacks.onStep?.(parsed as PipelineStep);
      } else if (eventName === "paused") {
        callbacks.onPaused?.({
          node: parsed.node,
          label: parsed.label,
          status: "PAUSED",
          duration_ms: 0,
          summary: parsed.summary,
        });
      } else if (eventName === "completed") {
        completedRecord = parsed as IncidentRecord;
        callbacks.onCompleted?.(completedRecord);
      } else if (eventName === "error") {
        const msg = parsed.detail || "Pipeline execution failed.";
        callbacks.onError?.(msg);
        throw new Error(msg);
      }
    }
  }

  if (!completedRecord) {
    throw new Error("Stream ended before returning an incident record.");
  }
  return completedRecord;
}

export async function updateWhy(
  incidentId: string,
  body: {
    why_id: string;
    action: "UPDATE" | "REMOVE";
    statement?: string;
    supporting_event_ids?: string[];
  },
): Promise<IncidentRecord> {
  const resp = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}/whys`, {
    method: "PATCH",
    headers: buildHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as IncidentRecord;
}

export async function updateBlame(
  incidentId: string,
  body: {
    finding_id: string;
    action: "REWRITE" | "ACKNOWLEDGE" | "REOPEN";
    custom_rewrite?: string;
    note?: string;
  },
): Promise<IncidentRecord> {
  const resp = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}/blame`, {
    method: "PATCH",
    headers: buildHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as IncidentRecord;
}

export async function submitReview(
  incidentId: string,
  body: { decision: "APPROVE" | "REJECT"; reviewer_name: string; note?: string },
): Promise<IncidentRecord> {
  const resp = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}/review`, {
    method: "POST",
    headers: buildHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as IncidentRecord;
}

export async function updateActionItem(
  incidentId: string,
  actionId: string,
  body: {
    status?: ActionItem["status"];
    title?: string;
    owner_role?: string;
    priority?: ActionItem["priority"];
    due_days?: 7 | 14 | 30;
  },
): Promise<IncidentRecord> {
  const resp = await fetch(
    `/api/incidents/${encodeURIComponent(incidentId)}/actions/${encodeURIComponent(actionId)}`,
    {
      method: "PATCH",
      headers: buildHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
    },
  );
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return (await resp.json()) as IncidentRecord;
}

export async function deleteIncident(incidentId: string): Promise<void> {
  const resp = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}`, {
    method: "DELETE",
    headers: buildHeaders(),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
}

export async function fetchActions(filters?: {
  category?: string;
  priority?: string;
  status?: string;
}): Promise<ActionItem[]> {
  const params = new URLSearchParams();
  if (filters?.category) params.set("category", filters.category);
  if (filters?.priority) params.set("priority", filters.priority);
  if (filters?.status) params.set("status", filters.status);
  const qs = params.toString() ? `?${params.toString()}` : "";
  const resp = await fetch(`/api/actions${qs}`, {
    headers: buildHeaders(),
    cache: "no-store",
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  const data = (await resp.json()) as { items: ActionItem[]; total: number };
  return data.items;
}

export async function downloadActionsCsv(filters?: {
  category?: string;
  priority?: string;
  status?: string;
}): Promise<void> {
  const params = new URLSearchParams();
  if (filters?.category) params.set("category", filters.category);
  if (filters?.priority) params.set("priority", filters.priority);
  if (filters?.status) params.set("status", filters.status);
  const qs = params.toString() ? `?${params.toString()}` : "";
  const resp = await fetch(`/api/actions/export.csv${qs}`, { headers: buildHeaders() });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "postmortemgraph-actions.csv";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function fetchIncidentMarkdown(incidentId: string): Promise<string> {
  const resp = await fetch(`/api/incidents/${encodeURIComponent(incidentId)}/export.md`, {
    headers: buildHeaders(),
  });
  if (!resp.ok) {
    throw new Error(await parseError(resp));
  }
  return await resp.text();
}

export function formatMinutes(value: number | null): string {
  if (value === null || value === undefined) {
    return "N/A";
  }
  return `${value}m`;
}
