import { useMemo, useState } from "react";
import {
  ChevronRight,
  Crosshair,
  Layers,
  List,
  MapPin,
  Plus,
} from "lucide-react";
import type { AppConfig, MapData, PriorityBand } from "../types";
import { agoFromIso, formatTime } from "../utils";
import { IncidentMap } from "../components/IncidentMap";
import { PriorityBadge, StatusBadge } from "../components/Badges";

interface MapPageProps {
  config: AppConfig | null;
  mapData: MapData | null;
  now: number;
  focusRef: string | null;
  onFocus: (ref: string) => void;
  onSelect: (ref: string) => void;
  onOpenQueue: () => void;
  onNewAlert: () => void;
}

const bandFilters: Array<{ value: "all" | PriorityBand; label: string }> = [
  { value: "all", label: "All" },
  { value: "P1", label: "P1" },
  { value: "P2", label: "P2" },
  { value: "P3", label: "P3" },
  { value: "P4", label: "P4" },
];

export function MapPage({
  config,
  mapData,
  now,
  focusRef,
  onFocus,
  onSelect,
  onOpenQueue,
  onNewAlert,
}: MapPageProps) {
  const [band, setBand] = useState<"all" | PriorityBand>("all");
  const points = mapData?.points ?? [];
  const filtered = useMemo(
    () => (band === "all" ? points : points.filter((point) => point.band === band)),
    [points, band],
  );
  const counts = useMemo(() => {
    const map: Record<string, number> = { all: points.length };
    for (const point of points) map[point.band] = (map[point.band] ?? 0) + 1;
    return map;
  }, [points]);

  return (
    <div className="page map-page">
      <header className="page-header">
        <div>
          <span className="eyebrow">Geospatial triage · active incidents</span>
          <h1>Live incident map</h1>
          <p>
            Markers use the deterministic effective band. Approximate locations are shown with a dashed ring and
            should be verified by the operator.
          </p>
        </div>
        <div className="page-header-actions">
          <div className="updated-chip">
            <Crosshair size={14} aria-hidden="true" />
            <span>{mapData ? `${points.length} plotted · ${formatTime(mapData.generated_at)}` : "Loading…"}</span>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onOpenQueue}>
            <List size={15} aria-hidden="true" />
            Queue
          </button>
          <button type="button" className="btn btn-primary" onClick={onNewAlert}>
            <Plus size={15} aria-hidden="true" />
            New alert
          </button>
        </div>
      </header>

      <section className="map-page-grid">
        <aside className="panel map-side-panel">
          <header className="panel-header map-side-header">
            <div>
              <span className="eyebrow">Mapped records</span>
              <h2>Active incidents</h2>
            </div>
            <span className="panel-count">{filtered.length}</span>
          </header>

          <div className="map-filter-row" role="group" aria-label="Priority filter">
            {bandFilters.map((option) => (
              <button
                key={option.value}
                type="button"
                className={`map-filter-chip ${option.value === "all" ? "is-all" : `is-${option.value.toLowerCase()} ${
                  band === option.value ? "is-active" : ""
                }`}`}
                onClick={() => setBand(option.value)}
                aria-pressed={band === option.value}
              >
                {option.label}
                <span>{counts[option.value] ?? 0}</span>
              </button>
            ))}
          </div>

          <div className="map-incident-list">
            {filtered.length ? (
              filtered.map((point) => (
                <button
                  type="button"
                  key={point.ref}
                  className={`map-list-item ${focusRef === point.ref ? "is-active" : ""}`}
                  onClick={() => {
                    onFocus(point.ref);
                    onSelect(point.ref);
                  }}
                >
                  <span className={`map-list-band band-${point.band.toLowerCase()}`}>{point.band}</span>
                  <span className="map-list-copy">
                    <span className="map-list-title">{point.title}</span>
                    <span className="map-list-meta">
                      <span className="mono-ref">{point.ref}</span>
                      <span>
                        <MapPin size={11} aria-hidden="true" />
                        {point.location_label}
                      </span>
                      <span>{agoFromIso(point.created_at, now)}</span>
                    </span>
                    <span className="map-list-bottom">
                      <StatusBadge status={point.status} />
                      <PriorityBadge band={point.band} score={point.score} size="sm" />
                      {point.location_precision === "approximate" ? (
                        <span className="approx-label">Approx. location</span>
                      ) : null}
                    </span>
                  </span>
                  <ChevronRight size={15} className="map-list-chevron" aria-hidden="true" />
                </button>
              ))
            ) : (
              <div className="mini-empty map-list-empty">
                <Layers size={20} aria-hidden="true" />
                <strong>No incidents in this filter</strong>
                <p>Choose another band or ingest a new alert.</p>
              </div>
            )}
          </div>

          <div className="map-side-foot">
            <span className="live-dot" />
            Map updates with active records. Resolved incidents remain in the queue and export.
          </div>
        </aside>

        <section className="panel map-hero-panel">
          <div className="map-hero-wrap">
            {mapData && config ? (
              <IncidentMap
                key={band}
                points={filtered}
                center={mapData.center ?? config.city.center}
                selectedRef={focusRef}
                onSelect={(ref) => {
                  onFocus(ref);
                  onSelect(ref);
                }}
                interactive
                fitPoints
                className="map-page-canvas"
              />
            ) : (
              <div className="map-loading skeleton-block" />
            )}
            <div className="map-page-legend">
              <span className="map-legend-title">
                <Layers size={13} aria-hidden="true" />
                Priority band
              </span>
              {(["P1", "P2", "P3", "P4"] as const).map((item) => (
                <span className="map-legend-item" key={item}>
                  <span className={`legend-dot legend-${item.toLowerCase()}`} />
                  {item}
                </span>
              ))}
              <span className="map-legend-divider" />
              <span className="map-legend-item">
                <span className="approx-legend" />
                Approx.
              </span>
            </div>
          </div>
        </section>
      </section>
    </div>
  );
}
