import { Camera, RadioTower, ScanLine, ShieldQuestion, UserRound, Users } from "lucide-react";
import type { FlagInfo, IncidentStatus, PriorityBand, SourceKey } from "../types";
import { BAND_LABELS, SOURCE_SHORT, STATUS_LABELS } from "../utils";

interface PriorityBadgeProps {
  band: PriorityBand;
  score?: number;
  overridden?: boolean;
  showLabel?: boolean;
  size?: "sm" | "md";
}

export function PriorityBadge({
  band,
  score,
  overridden = false,
  showLabel = false,
  size = "md",
}: PriorityBadgeProps) {
  return (
    <span
      className={`priority-badge priority-${band.toLowerCase()} priority-${size}`}
      title={overridden ? "Effective band after operator override" : BAND_LABELS[band]}
    >
      <span className="priority-dot" aria-hidden="true" />
      <span className="priority-code">{band}</span>
      {showLabel ? <span className="priority-label">{BAND_LABELS[band]}</span> : null}
      {score != null ? <span className="priority-score">{score}</span> : null}
      {overridden ? <span className="priority-override-mark">OVR</span> : null}
    </span>
  );
}

const statusColor: Record<string, string> = {
  new: "#5b9dff",
  acknowledged: "#ffc46b",
  in_progress: "#b28dff",
  resolved: "#4ecfa4",
  merged: "#7d8aa0",
};

export function StatusBadge({ status, label }: { status: IncidentStatus | string; label?: string }) {
  return (
    <span className={`status-badge status-${status}`}>
      <span
        className="status-dot"
        aria-hidden="true"
        style={{ background: statusColor[status] ?? "#7d8aa0" }}
      />
      {label ?? STATUS_LABELS[status] ?? status}
    </span>
  );
}

const sourceIcons: Record<string, typeof UserRound> = {
  operator: UserRound,
  cctv: Camera,
  sensor: RadioTower,
  anpr: ScanLine,
  crowd: Users,
};

export function SourceBadge({
  source,
  label,
  short = false,
}: {
  source: SourceKey | string;
  label?: string;
  short?: boolean;
}) {
  const Icon = sourceIcons[source] ?? ShieldQuestion;
  return (
    <span className="source-badge" title={label}>
      <Icon size={13} aria-hidden="true" />
      {short ? (SOURCE_SHORT[source as SourceKey] ?? source) : (label ?? source)}
    </span>
  );
}

export function PrecisionChip({ precision }: { precision: string }) {
  const labels: Record<string, string> = {
    exact: "Exact coordinates",
    landmark: "Landmark match",
    approximate: "Approximate",
  };
  return (
    <span className={`precision-chip precision-${precision}`}>
      {labels[precision] ?? precision}
    </span>
  );
}

export function FlagChip({ flag }: { flag: FlagInfo }) {
  return (
    <span className="flag-chip" title={flag.evidence || flag.label}>
      {flag.label}
      {flag.source === "llm" ? <span className="flag-source">AI</span> : null}
    </span>
  );
}

export function ConfidencePill({ score, label }: { score: number; label: string }) {
  const tone = score >= 80 ? "high" : score >= 60 ? "moderate" : "low";
  return (
    <span className={`confidence-pill confidence-${tone}`}>
      <span className="confidence-dot" aria-hidden="true" />
      {score}% {label}
    </span>
  );
}
