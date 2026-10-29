import { Copy, Inbox, MapPin, Siren } from "lucide-react";
import type { IncidentSummary } from "../types";
import { agoFromIso, formatDateTime, truncate } from "../utils";
import { PriorityBadge, StatusBadge, SourceBadge } from "./Badges";

interface IncidentTableProps {
  incidents: IncidentSummary[];
  now: number;
  onSelect: (ref: string) => void;
  loading?: boolean;
  compact?: boolean;
  emptyTitle?: string;
  emptyMessage?: string;
}

const SKELETON_ROWS = [0, 1, 2, 3, 4];

export function IncidentTable({
  incidents,
  now,
  onSelect,
  loading = false,
  compact = false,
  emptyTitle = "No incidents match these filters",
  emptyMessage = "Adjust the filters or ingest a new alert to populate the queue.",
}: IncidentTableProps) {
  if (loading) {
    return (
      <div className={`incident-table ${compact ? "is-compact" : ""}`} aria-busy="true">
        <div className="incident-table-head" aria-hidden="true">
          <span>Priority</span>
          <span>Incident</span>
          <span>Location</span>
          <span>Source</span>
          <span>Status</span>
          <span>Age</span>
        </div>
        {SKELETON_ROWS.map((row) => (
          <div className="incident-row skeleton-row" key={row}>
            <span className="skeleton skeleton-badge" />
            <span>
              <span className="skeleton skeleton-line skeleton-title" />
              <span className="skeleton skeleton-line skeleton-sub" />
            </span>
            <span className="skeleton skeleton-line" />
            <span className="skeleton skeleton-badge" />
            <span className="skeleton skeleton-badge" />
            <span className="skeleton skeleton-line skeleton-short" />
          </div>
        ))}
      </div>
    );
  }

  if (!incidents.length) {
    return (
      <div className="empty-state">
        <span className="empty-icon">
          {emptyTitle.toLowerCase().includes("incident") ? (
            <Inbox size={22} aria-hidden="true" />
          ) : (
            <Siren size={22} aria-hidden="true" />
          )}
        </span>
        <strong>{emptyTitle}</strong>
        <p>{emptyMessage}</p>
      </div>
    );
  }

  return (
    <div className={`incident-table ${compact ? "is-compact" : ""}`}>
      <div className="incident-table-head" aria-hidden="true">
        <span>Priority</span>
        <span>Incident</span>
        <span>Location</span>
        <span>Source</span>
        <span>Status</span>
        <span>Age</span>
      </div>
      {incidents.map((incident) => {
        const effectiveBand = incident.priority.effective_band;
        return (
          <button
            type="button"
            className={`incident-row band-row-${effectiveBand.toLowerCase()} ${
              incident.status === "merged" ? "is-merged" : ""
            }`}
            key={incident.ref}
            onClick={() => onSelect(incident.ref)}
            title={`Open ${incident.ref} — ${incident.title}`}
          >
            <span className="cell-priority">
              <PriorityBadge
                band={effectiveBand}
                score={incident.priority.score}
                overridden={incident.priority.overridden}
              />
            </span>

            <span className="cell-incident">
              <span className="incident-title-line">
                {incident.is_ongoing ? <span className="ongoing-dot" title="Ongoing" /> : null}
                <span className="incident-title">{truncate(incident.title, compact ? 72 : 110)}</span>
              </span>
              <span className="incident-sub">
                <span className="mono-ref">{incident.ref}</span>
                <span className="sub-sep">·</span>
                {incident.category_label}
                <span className="sub-sep">·</span>
                <span className={`severity-mini severity-${incident.severity.toLowerCase()}`}>
                  {incident.severity}
                </span>
                {incident.duplicate_suggestions > 0 ? (
                  <span className="duplicate-mini" title={`${incident.duplicate_suggestions} duplicate review(s)`}>
                    <Copy size={11} aria-hidden="true" />
                    {incident.duplicate_suggestions}
                  </span>
                ) : null}
              </span>
            </span>

            <span className="cell-location">
              <MapPin size={13} aria-hidden="true" />
              <span>{truncate(incident.location.label, 34)}</span>
              {incident.location.precision === "approximate" ? <em>approx.</em> : null}
            </span>

            <span className="cell-source">
              <SourceBadge source={incident.source.key} label={incident.source.short} short />
            </span>

            <span className="cell-status">
              <StatusBadge status={incident.status} label={incident.status_label} />
            </span>

            <span className="cell-age" title={formatDateTime(incident.created_at)}>
              {agoFromIso(incident.created_at, now)}
            </span>
          </button>
        );
      })}
    </div>
  );
}
