import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Copy,
  Download,
  Plus,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { api, ApiError, exportDataUrl } from "../api";
import type { AppConfig, IncidentSummary } from "../types";
import { formatTime } from "../utils";
import { IncidentTable } from "../components/IncidentTable";

export interface QueuePreset {
  priority?: string;
  duplicatesOnly?: boolean;
}

interface IncidentsViewProps {
  config: AppConfig | null;
  now: number;
  refreshToken: number;
  preset: QueuePreset | null;
  onSelect: (ref: string) => void;
  onNewAlert: () => void;
}

const statusOptions = [
  { value: "active", label: "Active" },
  { value: "new", label: "New" },
  { value: "acknowledged", label: "Acknowledged" },
  { value: "in_progress", label: "In progress" },
  { value: "resolved", label: "Resolved" },
  { value: "all", label: "All" },
];

const priorityOptions = ["all", "P1", "P2", "P3", "P4"] as const;

export function IncidentsView({
  config,
  now,
  refreshToken,
  preset,
  onSelect,
  onNewAlert,
}: IncidentsViewProps) {
  const [status, setStatus] = useState("active");
  const [priority, setPriority] = useState("all");
  const [category, setCategory] = useState("all");
  const [duplicatesOnly, setDuplicatesOnly] = useState(false);
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [items, setItems] = useState<IncidentSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastLoaded, setLastLoaded] = useState<Date | null>(null);
  const [localTick, setLocalTick] = useState(0);
  const requestSequence = useRef(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 320);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    if (!preset) return;
    setStatus("active");
    setPriority(preset.priority ?? "all");
    setDuplicatesOnly(Boolean(preset.duplicatesOnly));
    setCategory("all");
    setQuery("");
    setDebouncedQuery("");
  }, [preset]);

  useEffect(() => {
    if (!items.length) setLoading(true);
    setRefreshing(true);
    const sequence = ++requestSequence.current;
    api
      .getIncidents({
        status,
        priority: priority === "all" ? "all" : priority,
        category: category === "all" ? undefined : category,
        q: debouncedQuery || undefined,
        limit: 200,
      })
      .then((response) => {
        if (sequence !== requestSequence.current) return;
        setItems(response.items);
        setTotal(response.total);
        setError(null);
        setLastLoaded(new Date());
      })
      .catch((caught) => {
        if (sequence !== requestSequence.current) return;
        setError(caught instanceof ApiError ? caught.message : "The queue could not be loaded.");
      })
      .finally(() => {
        if (sequence !== requestSequence.current) return;
        setLoading(false);
        setRefreshing(false);
      });
  }, [status, priority, category, debouncedQuery, refreshToken, localTick]);

  useEffect(() => {
    const timer = window.setInterval(() => setLocalTick((value) => value + 1), 30000);
    return () => window.clearInterval(timer);
  }, []);

  const filteredItems = useMemo(
    () => (duplicatesOnly ? items.filter((incident) => incident.duplicate_suggestions > 0) : items),
    [items, duplicatesOnly],
  );

  const hasFilters =
    status !== "active" ||
    priority !== "all" ||
    category !== "all" ||
    duplicatesOnly ||
    query.trim() !== "";

  function clearFilters() {
    setStatus("active");
    setPriority("all");
    setCategory("all");
    setDuplicatesOnly(false);
    setQuery("");
    setDebouncedQuery("");
  }

  return (
    <div className="page incidents-page">
      <header className="page-header">
        <div>
          <span className="eyebrow">Triage backlog · human review</span>
          <h1>Incident queue</h1>
          <p>
            Search, filter and inspect every alert. Scores are computed deterministically; unresolved records are
            ordered by effective priority.
          </p>
        </div>
        <div className="page-header-actions">
          <div className="updated-chip">
            <RefreshCw size={13} className={refreshing ? "spin" : ""} aria-hidden="true" />
            <span>{lastLoaded ? `Synced ${formatTime(lastLoaded.toISOString())}` : "Loading…"}</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setLocalTick((value) => value + 1)}
            disabled={refreshing}
          >
            <RefreshCw size={15} className={refreshing ? "spin" : ""} aria-hidden="true" />
            Refresh
          </button>
          <a className="btn btn-ghost" href={exportDataUrl()} target="_blank" rel="noreferrer">
            <Download size={15} aria-hidden="true" />
            Export JSON
          </a>
          <button type="button" className="btn btn-primary" onClick={onNewAlert}>
            <Plus size={15} aria-hidden="true" />
            New alert
          </button>
        </div>
      </header>

      <section className="filter-panel">
        <div className="filter-primary-row">
          <label className="search-field">
            <Search size={16} aria-hidden="true" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search reference, title, location or report text"
              maxLength={120}
            />
            {query ? (
              <button type="button" onClick={() => setQuery("")} aria-label="Clear search">
                <X size={14} aria-hidden="true" />
              </button>
            ) : null}
          </label>

          <div className="filter-control">
            <span className="filter-label">
              <SlidersHorizontal size={13} aria-hidden="true" />
              Category
            </span>
            <select className="input select compact-select" value={category} onChange={(event) => setCategory(event.target.value)}>
              <option value="all">All categories</option>
              {(config?.taxonomy.categories ?? fallbackCategories).map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className={`filter-toggle ${duplicatesOnly ? "is-active" : ""}`}
            onClick={() => setDuplicatesOnly((value) => !value)}
            aria-pressed={duplicatesOnly}
          >
            <Copy size={14} aria-hidden="true" />
            Duplicate reviews
          </button>

          {hasFilters ? (
            <button type="button" className="text-btn clear-filters" onClick={clearFilters}>
              <X size={13} aria-hidden="true" />
              Clear filters
            </button>
          ) : null}
        </div>

        <div className="filter-secondary-row">
          <div className="segmented" role="group" aria-label="Status filter">
            {statusOptions.map((option) => (
              <button
                key={option.value}
                type="button"
                className={status === option.value ? "is-active" : ""}
                onClick={() => setStatus(option.value)}
                aria-pressed={status === option.value}
              >
                {option.label}
              </button>
            ))}
          </div>

          <div className="priority-filter" role="group" aria-label="Priority filter">
            {priorityOptions.map((option) => (
              <button
                key={option}
                type="button"
                className={`priority-filter-button ${option === "all" ? "is-all" : `is-${option.toLowerCase()}`} ${
                  priority === option ? "is-active" : ""
                }`}
                onClick={() => setPriority(option)}
                aria-pressed={priority === option}
              >
                {option === "all" ? "All priorities" : option}
              </button>
            ))}
          </div>
        </div>
      </section>

      {error ? (
        <div className="queue-error" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <span>{error}</span>
          <button type="button" className="text-btn" onClick={() => setLocalTick((value) => value + 1)}>
            Retry
          </button>
        </div>
      ) : null}

      <section className="panel queue-results-panel">
        <header className="panel-header">
          <div>
            <span className="eyebrow">Filtered records</span>
            <h2>
              {duplicatesOnly ? "Duplicate review queue" : "Incident records"}
            </h2>
          </div>
          <div className="panel-header-actions">
            <span className="panel-count">
              {filteredItems.length} shown
              {duplicatesOnly && total !== filteredItems.length ? ` · ${items.length} fetched` : ""}
            </span>
            <span className="panel-count subtle">{total} total matching API filter</span>
          </div>
        </header>
        <IncidentTable
          incidents={filteredItems}
          now={now}
          onSelect={onSelect}
          loading={loading && !filteredItems.length}
          emptyTitle={duplicatesOnly ? "No pending duplicate reviews" : "No incidents match these filters"}
          emptyMessage={
            duplicatesOnly
              ? "There are no active records with duplicate suggestions. Adjust the status or priority filters."
              : "Try a broader search, another status, or ingest a new alert."
          }
        />
      </section>
    </div>
  );
}

const fallbackCategories = [
  { key: "collision", label: "Vehicle collision" },
  { key: "fire", label: "Fire or smoke" },
  { key: "medical", label: "Medical emergency" },
  { key: "flood", label: "Flooding or water" },
  { key: "crime", label: "Security incident" },
  { key: "infrastructure", label: "Infrastructure fault" },
  { key: "weather", label: "Severe weather" },
  { key: "hazard", label: "Road hazard" },
  { key: "congestion", label: "Traffic disruption" },
  { key: "other", label: "Unclassified incident" },
];
