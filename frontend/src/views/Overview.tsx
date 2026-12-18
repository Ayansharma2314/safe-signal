import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  Copy,
  Gauge,
  MapPin,
  RadioTower,
  ShieldCheck,
  Siren,
  Sparkles,
} from "lucide-react";
import type {
  AppConfig,
  DashboardSummary,
  IncidentSummary,
  MapData,
} from "../types";
import { formatTime, timeAgo } from "../utils";
import { IncidentMap } from "../components/IncidentMap";
import { IncidentTable } from "../components/IncidentTable";
import { KpiCard } from "../components/KpiCard";
import { PriorityBadge, SourceBadge, StatusBadge } from "../components/Badges";

interface OverviewProps {
  summary: DashboardSummary | null;
  incidents: IncidentSummary[];
  mapData: MapData | null;
  config: AppConfig | null;
  now: number;
  loading: boolean;
  onSelect: (ref: string) => void;
  onOpenQueue: (preset?: { priority?: string; duplicatesOnly?: boolean }) => void;
  onOpenMap: () => void;
  onOpenSystem: () => void;
  onNewAlert: () => void;
}

export function Overview({
  summary,
  incidents,
  mapData,
  config,
  now,
  loading,
  onSelect,
  onOpenQueue,
  onOpenMap,
  onOpenSystem,
  onNewAlert,
}: OverviewProps) {
  const activeIncidents = incidents;
  const attention = [...activeIncidents]
    .filter(
      (incident) =>
        incident.priority.effective_band === "P1" ||
        incident.priority.effective_band === "P2" ||
        incident.duplicate_suggestions > 0 ||
        incident.status === "new",
    )
    .slice(0, 5);
  const sourceCounts = sourceBreakdown(activeIncidents);
  const maxSource = Math.max(1, ...sourceCounts.map((item) => item.count));

  return (
    <div className="page overview-page">
      <header className="page-header">
        <div>
          <span className="eyebrow">{config?.city.name ?? "Raipur District, Chhattisgarh"} · live operations</span>
          <h1>Operations overview</h1>
          <p>
            Fragmented alerts become traceable records. Priority is deterministic; every safety decision stays
            with a human operator.
          </p>
        </div>
        <div className="page-header-actions">
          <div className="updated-chip">
            <Clock3 size={14} aria-hidden="true" />
            <span>{summary ? `Updated ${formatTime(summary.generated_at)}` : "Connecting…"}</span>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onOpenMap}>
            <MapPin size={15} aria-hidden="true" />
            Open map
          </button>
          <button type="button" className="btn btn-primary" onClick={onNewAlert}>
            <Sparkles size={15} aria-hidden="true" />
            Ingest alert
          </button>
        </div>
      </header>

      <section className="kpi-grid" aria-label="Operations summary">
        <KpiCard
          label="Active incidents"
          value={summary?.active_count ?? "—"}
          hint={`${summary?.unacknowledged ?? 0} awaiting acknowledgement`}
          icon={Siren}
          tone="info"
          onClick={() => onOpenQueue()}
        />
        <KpiCard
          label="P1 critical"
          value={summary?.p1_count ?? "—"}
          hint={`${summary?.p2_count ?? 0} high-priority open`}
          icon={AlertTriangle}
          tone="critical"
          emphasis
          onClick={() => onOpenQueue({ priority: "P1" })}
        />
        <KpiCard
          label="Duplicate reviews"
          value={summary?.awaiting_review ?? "—"}
          hint="Human review required"
          icon={Copy}
          tone="warning"
          onClick={() => onOpenQueue({ duplicatesOnly: true })}
        />
        <KpiCard
          label="Resolved today"
          value={summary?.resolved_today ?? "—"}
          hint="Since 00:00 IST"
          icon={CheckCircle2}
          tone="success"
        />
        <KpiCard
          label="Briefs drafted"
          value={summary?.briefs_ready ?? "—"}
          hint="Advisory drafts, never dispatch orders"
          icon={Sparkles}
          tone="default"
          onClick={onOpenSystem}
        />
      </section>

      <div className="overview-grid">
        <div className="overview-main">
          <section className="panel map-panel">
            <header className="panel-header">
              <div>
                <span className="eyebrow">Geospatial view</span>
                <h2>Active incident map</h2>
              </div>
              <div className="panel-header-actions">
                <span className="panel-count">{mapData?.points.length ?? 0} mapped</span>
                <button type="button" className="text-btn" onClick={onOpenMap}>
                  Full map
                  <ArrowUpRight size={13} aria-hidden="true" />
                </button>
              </div>
            </header>
            <div className="overview-map-wrap">
              {mapData && config ? (
                <IncidentMap
                  points={mapData.points}
                  center={mapData.center ?? config.city.center}
                  onSelect={onSelect}
                  interactive={false}
                  className="overview-map"
                />
              ) : (
                <div className="map-loading skeleton-block" />
              )}
              <div className="map-legend">
                <span className="map-legend-title">Priority</span>
                {(["P1", "P2", "P3", "P4"] as const).map((band) => (
                  <span className="map-legend-item" key={band}>
                    <span className={`legend-dot legend-${band.toLowerCase()}`} />
                    {band}
                  </span>
                ))}
              </div>
            </div>
          </section>

          <section className="panel queue-panel">
            <header className="panel-header">
              <div>
                <span className="eyebrow">Priority queue</span>
                <h2>Active incidents</h2>
              </div>
              <div className="panel-header-actions">
                <span className="panel-count">{activeIncidents.length} records</span>
                <button type="button" className="text-btn" onClick={() => onOpenQueue()}>
                  View all
                  <ArrowRight size={13} aria-hidden="true" />
                </button>
              </div>
            </header>
            <IncidentTable
              incidents={activeIncidents.slice(0, 6)}
              now={now}
              onSelect={onSelect}
              loading={loading && !activeIncidents.length}
              compact
              emptyTitle="The active queue is clear"
              emptyMessage="No unresolved incidents. Ingest or simulate an alert to exercise the triage workflow."
            />
          </section>
        </div>

        <aside className="overview-side">
          <section className="panel attention-panel">
            <header className="panel-header">
              <div>
                <span className="eyebrow">Operator focus</span>
                <h2>Needs attention</h2>
              </div>
              <span className="attention-count">{attention.length}</span>
            </header>
            {attention.length ? (
              <div className="attention-list">
                {attention.map((incident, index) => (
                  <button
                    type="button"
                    className="attention-item"
                    key={incident.ref}
                    onClick={() => onSelect(incident.ref)}
                  >
                    <span className={`attention-rank rank-${incident.priority.effective_band.toLowerCase()}`}>
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span className="attention-copy">
                      <span className="attention-title">{incident.title}</span>
                      <span className="attention-meta">
                        <span>{incident.ref}</span>
                        <span>{incident.location.label}</span>
                        <span>{timeAgo(incident.created_at, now)}</span>
                      </span>
                      <span className="attention-badges">
                        <PriorityBadge band={incident.priority.effective_band} size="sm" />
                        <StatusBadge status={incident.status} label={incident.status_label} />
                        {incident.duplicate_suggestions > 0 ? (
                          <span className="attention-dup">
                            <Copy size={11} aria-hidden="true" />
                            {incident.duplicate_suggestions} duplicate
                          </span>
                        ) : null}
                      </span>
                    </span>
                    <ArrowUpRight size={14} className="attention-arrow" aria-hidden="true" />
                  </button>
                ))}
              </div>
            ) : (
              <div className="mini-empty">
                <CheckCircle2 size={20} aria-hidden="true" />
                <strong>No urgent reviews</strong>
                <p>High-priority and duplicate-review items will surface here.</p>
              </div>
            )}
            <button type="button" className="panel-footer-link" onClick={() => onOpenQueue()}>
              Open full queue
              <ArrowRight size={13} aria-hidden="true" />
            </button>
          </section>

          <section className="panel source-panel">
            <header className="panel-header">
              <div>
                <span className="eyebrow">Signal mix</span>
                <h2>Active by source</h2>
              </div>
              <RadioTower size={17} className="panel-header-icon" aria-hidden="true" />
            </header>
            <div className="source-bars">
              {(config?.taxonomy.sources ?? fallbackSources).map((source) => {
                const count = sourceCounts.find((item) => item.key === source.key)?.count ?? 0;
                return (
                  <div className="source-bar-row" key={source.key}>
                    <div className="source-bar-head">
                      <SourceBadge source={source.key} label={source.label} />
                      <span>
                        <strong>{count}</strong>
                        <small>{Math.round(source.reliability * 100)}% reliability</small>
                      </span>
                    </div>
                    <div className="source-bar-track" aria-hidden="true">
                      <span style={{ width: `${(count / maxSource) * 100}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="source-footnote">
              <ShieldCheck size={13} aria-hidden="true" />
              Source reliability is one fixed input to the score, not an AI judgement.
            </div>
          </section>

          <button type="button" className="model-mini-card" onClick={onOpenSystem}>
            <span className="model-mini-icon">
              <Gauge size={19} aria-hidden="true" />
            </span>
            <span className="model-mini-copy">
              <span className="eyebrow">Transparent scoring</span>
              <strong>Model v{config?.scoring.model_version ?? "1.0.0"}</strong>
              <small>
                {config?.scoring.weights.length ?? 6} weighted factors · critical floor{" "}
                {config?.scoring.critical_floor ?? 80}
              </small>
            </span>
            <ArrowUpRight size={15} aria-hidden="true" />
          </button>
        </aside>
      </div>

      <div className="guardrail-strip">
        <div className="guardrail-strip-main">
          <span className="guardrail-strip-icon">
            <ShieldCheck size={19} aria-hidden="true" />
          </span>
          <div>
            <strong>AI assists. Humans decide.</strong>
            <p>
              The LLM extracts facts and drafts checklists. It cannot set priority, dispatch resources or control
              traffic infrastructure. Every mutation is audited.
            </p>
          </div>
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onOpenSystem}>
          Read the guardrails
          <ArrowRight size={13} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

function sourceBreakdown(incidents: IncidentSummary[]) {
  const counts = new Map<string, number>();
  for (const incident of incidents) {
    counts.set(incident.source.key, (counts.get(incident.source.key) ?? 0) + 1);
  }
  return Array.from(counts.entries()).map(([key, count]) => ({ key, count }));
}

const fallbackSources: AppConfig["taxonomy"]["sources"] = [
  { key: "operator", label: "Human operator", short: "Operator", reliability: 0.9 },
  { key: "cctv", label: "CCTV analytics", short: "CCTV", reliability: 0.8 },
  { key: "sensor", label: "IoT sensor", short: "Sensor", reliability: 0.75 },
  { key: "anpr", label: "ANPR camera", short: "ANPR", reliability: 0.65 },
  { key: "crowd", label: "Crowd report", short: "Crowd", reliability: 0.55 },
];
