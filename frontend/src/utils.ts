import type { PriorityBand, SourceKey } from "./types";

export const BAND_COLORS: Record<PriorityBand, string> = {
  P1: "#ff5d6c",
  P2: "#ffab4a",
  P3: "#f4d35e",
  P4: "#4fd7a5",
};

export const BAND_LABELS: Record<PriorityBand, string> = {
  P1: "Critical",
  P2: "High",
  P3: "Moderate",
  P4: "Low",
};

export const STATUS_LABELS: Record<string, string> = {
  new: "New",
  acknowledged: "Acknowledged",
  in_progress: "In progress",
  resolved: "Resolved",
  merged: "Merged",
};

export const SOURCE_LABELS: Record<SourceKey, string> = {
  operator: "Human operator",
  cctv: "CCTV analytics",
  sensor: "IoT sensor",
  anpr: "ANPR camera",
  crowd: "Crowd report",
};

export const SOURCE_SHORT: Record<SourceKey, string> = {
  operator: "Operator",
  cctv: "CCTV",
  sensor: "Sensor",
  anpr: "ANPR",
  crowd: "Crowd",
};

export const SOURCE_OPTIONS: Array<{ value: SourceKey; label: string; hint: string }> = [
  { value: "operator", label: "Operator", hint: "Human observation" },
  { value: "cctv", label: "CCTV", hint: "Simulated camera analytics" },
  { value: "sensor", label: "Sensor", hint: "Simulated IoT feed" },
  { value: "anpr", label: "ANPR", hint: "Simulated plate camera" },
  { value: "crowd", label: "Crowd", hint: "Public report" },
];

const istDate = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const istTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

const istClock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  weekday: "short",
  day: "2-digit",
  month: "short",
});

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return "—";
  return `${istDate.format(value)} IST`;
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return "—";
  return istTime.format(value);
}

export function formatClock(date: Date): string {
  return `${istTime.format(date)} IST`;
}

export function formatDateChip(date: Date): string {
  return istClock.format(date);
}

export function timeAgo(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "—";
  const value = new Date(iso).getTime();
  if (Number.isNaN(value)) return "—";
  const seconds = Math.max(0, Math.floor((now - value) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    const remainder = minutes % 60;
    return remainder ? `${hours}h ${remainder}m ago` : `${hours}h ago`;
  }
  const days = Math.floor(hours / 24);
  if (days < 7) {
    const remainder = hours % 24;
    return remainder ? `${days}d ${remainder}h ago` : `${days}d ago`;
  }
  return formatDateTime(iso);
}

export function ageFromMinutes(minutes: number | null | undefined): string {
  if (minutes == null) return "—";
  if (minutes < 1) return "<1m";
  if (minutes < 60) return `${Math.floor(minutes)}m`;
  const hours = Math.floor(minutes / 60);
  const remainder = Math.floor(minutes % 60);
  if (hours < 24) return remainder ? `${hours}h ${remainder}m` : `${hours}h`;
  return `${Math.floor(hours / 24)}d`;
}

export function agoFromIso(iso: string, now = Date.now()): string {
  return timeAgo(iso, now).replace(" ago", "");
}

export function formatPercent(value: number, fraction = false): string {
  const percent = fraction ? value * 100 : value;
  return `${Math.round(percent)}%`;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "OP";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function titleCase(value: string): string {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function truncate(value: string, length = 120): string {
  if (value.length <= length) return value;
  return `${value.slice(0, length - 1).trimEnd()}…`;
}

export function prettyJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function readCsvHeader(value: string | null): string[] {
  return value ? value.split(",").map((item) => item.trim()).filter(Boolean) : [];
}

type ActionTone = "neutral" | "info" | "success" | "warning" | "danger";

export function actionMeta(action: string): { label: string; tone: ActionTone } {
  const map: Record<string, { label: string; tone: ActionTone }> = {
    "alert.received": { label: "Alert received", tone: "info" },
    "triage.completed": { label: "Triage completed", tone: "info" },
    "extraction.fallback": { label: "Rules fallback", tone: "warning" },
    "report.linked": { label: "Report corroborated", tone: "success" },
    "duplicate.suggested": { label: "Duplicate suggested", tone: "warning" },
    "duplicate.candidate": { label: "Duplicate candidate", tone: "warning" },
    "duplicate.rejected": { label: "Duplicate rejected", tone: "neutral" },
    "incident.acknowledged": { label: "Acknowledged", tone: "info" },
    "incident.in_progress": { label: "Response started", tone: "info" },
    "incident.resolved": { label: "Resolved", tone: "success" },
    "incident.reopened": { label: "Reopened", tone: "warning" },
    "priority.overridden": { label: "Priority overridden", tone: "warning" },
    "priority.override_cleared": { label: "Override cleared", tone: "neutral" },
    "incident.merged": { label: "Merged into another", tone: "neutral" },
    "incident.merged_in": { label: "Absorbed duplicate", tone: "neutral" },
    "brief.generated": { label: "Brief drafted", tone: "info" },
    "checklist.approved": { label: "Checklist item approved", tone: "info" },
    "checklist.done": { label: "Checklist item done", tone: "success" },
    "checklist.added": { label: "Checklist item added", tone: "neutral" },
    "checklist.suggested": { label: "Checklist item reset", tone: "neutral" },
  };
  return map[action] ?? { label: titleCase(action), tone: "neutral" };
}

export function sourceShort(source: string): string {
  return SOURCE_SHORT[source as SourceKey] ?? source;
}

export function operatorStorageKey(): string {
  return "safesignal.operator";
}

export function loadOperator(): string {
  try {
    return localStorage.getItem(operatorStorageKey()) || "Control Room";
  } catch {
    return "Control Room";
  }
}

export function saveOperator(name: string): void {
  try {
    localStorage.setItem(operatorStorageKey(), name);
  } catch {
    // Local storage can be unavailable in private contexts. The in-memory value
    // still works for the current session.
  }
}

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return Boolean(
    target.closest(
      "input, textarea, select, [contenteditable='true'], [role='textbox'], [role='combobox']",
    ),
  );
}
