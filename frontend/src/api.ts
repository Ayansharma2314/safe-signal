import type {
  AppConfig,
  ChecklistItem,
  DashboardSummary,
  DuplicateDecisionResponse,
  Health,
  IncidentDetail,
  IncidentSummary,
  IncidentsResponse,
  IngestPayload,
  IngestResponse,
  MapData,
  PriorityBand,
  SampleAlert,
  SimulateResponse,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";
const API_ROOT = `${API_BASE}/api`;

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function formatDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          const loc = "loc" in item && Array.isArray(item.loc) ? item.loc.filter((part: unknown) => part !== "body").join(".") : "";
          return `${loc ? `${loc}: ` : ""}${String(item.msg)}`;
        }
        return String(item);
      })
      .join(" · ");
  }
  if (detail && typeof detail === "object") return JSON.stringify(detail);
  return "";
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_ROOT}${path}`, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError("The SafeSignal API is unreachable. Check that the backend is running.", 0, null);
  }

  const raw = await response.text();
  let data: unknown = null;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw;
    }
  }

  if (!response.ok) {
    const detail = data && typeof data === "object" && "detail" in data ? (data as { detail: unknown }).detail : data;
    throw new ApiError(
      formatDetail(detail) || `Request failed with status ${response.status}.`,
      response.status,
      data,
    );
  }

  return data as T;
}

function operatorHeaders(operator: string): HeadersInit {
  return { "X-Operator": operator.trim() || "Operator" };
}

function jsonBody(body: unknown, operator?: string): RequestInit {
  return {
    method: "POST",
    body: JSON.stringify(body),
    headers: operator ? operatorHeaders(operator) : undefined,
  };
}

export const api = {
  getHealth: () => request<Health>("/health"),

  getConfig: () => request<AppConfig>("/config"),

  getSummary: () => request<DashboardSummary>("/dashboard/summary"),

  getIncidents: (params: {
    status?: string;
    priority?: string;
    category?: string;
    q?: string;
    limit?: number;
    offset?: number;
  } = {}) => {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.priority) query.set("priority", params.priority);
    if (params.category) query.set("category", params.category);
    if (params.q) query.set("q", params.q);
    if (params.limit != null) query.set("limit", String(params.limit));
    if (params.offset != null) query.set("offset", String(params.offset));
    return request<IncidentsResponse>(`/incidents${query.size ? `?${query.toString()}` : ""}`);
  },

  getIncident: (ref: string) =>
    request<{ incident: IncidentDetail }>(`/incidents/${encodeURIComponent(ref)}`),

  getMap: () => request<MapData>("/map/incidents"),

  getSamples: () => request<{ items: SampleAlert[] }>("/sample-alerts"),

  createAlert: (payload: IngestPayload, operator: string) =>
    request<IngestResponse>("/alerts", jsonBody(payload, operator)),

  simulate: (operator: string) =>
    request<SimulateResponse>("/demo/simulate", {
      method: "POST",
      headers: operatorHeaders(operator),
    }),

  updateStatus: (ref: string, status: "acknowledged" | "in_progress", operator: string, note?: string) =>
    request<{ incident: IncidentDetail }>(
      `/incidents/${encodeURIComponent(ref)}/status`,
      jsonBody({ status, note: note ?? null }, operator),
    ),

  resolve: (ref: string, code: string, note: string, operator: string) =>
    request<{ incident: IncidentDetail }>(
      `/incidents/${encodeURIComponent(ref)}/resolve`,
      jsonBody({ code, note }, operator),
    ),

  reopen: (ref: string, note: string, operator: string) =>
    request<{ incident: IncidentDetail }>(
      `/incidents/${encodeURIComponent(ref)}/reopen`,
      jsonBody({ note }, operator),
    ),

  overridePriority: (ref: string, band: PriorityBand, reason: string, operator: string) =>
    request<{ incident: IncidentDetail }>(
      `/incidents/${encodeURIComponent(ref)}/priority-override`,
      jsonBody({ band, reason }, operator),
    ),

  clearPriorityOverride: (ref: string, operator: string) =>
    request<{ incident: IncidentDetail }>(`/incidents/${encodeURIComponent(ref)}/priority-override`, {
      method: "DELETE",
      headers: operatorHeaders(operator),
    }),

  generateBrief: (ref: string, operator: string) =>
    request<{ incident: IncidentDetail }>(`/incidents/${encodeURIComponent(ref)}/brief`, {
      method: "POST",
      headers: operatorHeaders(operator),
    }),

  updateChecklist: (
    ref: string,
    item: ChecklistItem,
    status: ChecklistItem["status"],
    operator: string,
  ) =>
    request<{ incident: IncidentDetail }>(
      `/incidents/${encodeURIComponent(ref)}/checklist/${item.id}`,
      {
        method: "PATCH",
        body: JSON.stringify({ status }),
        headers: operatorHeaders(operator),
      },
    ),

  addChecklist: (ref: string, label: string, detail: string, operator: string) =>
    request<{ incident: IncidentDetail }>(
      `/incidents/${encodeURIComponent(ref)}/checklist`,
      jsonBody({ label, detail }, operator),
    ),

  decideDuplicate: (
    ref: string,
    linkId: number,
    decision: "accept" | "reject",
    operator: string,
  ) =>
    request<DuplicateDecisionResponse>(
      `/incidents/${encodeURIComponent(ref)}/duplicates/${linkId}/${decision}`,
      {
        method: "POST",
        headers: operatorHeaders(operator),
      },
    ),
};

export function exportDataUrl(): string {
  return `${API_ROOT}/export/incidents`;
}

export function apiDocsUrl(): string {
  return `${API_ROOT}/docs`;
}

export type { IncidentSummary };
