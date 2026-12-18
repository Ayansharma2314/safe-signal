import type { ReactNode } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Ban,
  BookOpen,
  Bot,
  CheckCircle2,
  Clock3,
  Cpu,
  Database,
  Download,
  ExternalLink,
  FileJson,
  GitMerge,
  RadioTower,
  RefreshCw,
  Scale,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { apiDocsUrl, exportDataUrl } from "../api";
import type { AppConfig, DashboardSummary, Health } from "../types";
import { formatDateTime, formatPercent } from "../utils";

interface SystemPageProps {
  config: AppConfig | null;
  health: Health | null;
  summary: DashboardSummary | null;
  refreshing: boolean;
  onRefresh: () => void;
  onOpenQueue: () => void;
}

export function SystemPage({
  config,
  health,
  summary,
  refreshing,
  onRefresh,
  onOpenQueue,
}: SystemPageProps) {
  const llmEnabled = config?.llm.enabled ?? health?.llm.enabled ?? false;
  const llmConfigured = config?.llm.configured ?? health?.llm.configured ?? false;
  const llmModel = config?.llm.model ?? health?.llm.model ?? null;
  const llmHost = config?.llm.base_host ?? "";
  const weights = config?.scoring.weights ?? [];
  const bands = [...(config?.scoring.bands ?? [])].sort((left, right) => right.min - left.min);
  const sources = config?.taxonomy.sources ?? [];
  const dedupe = config?.dedupe;

  return (
    <div className="page system-page">
      <header className="page-header">
        <div>
          <span className="eyebrow">Assurance · model card</span>
          <h1>System &amp; model</h1>
          <p>
            What the system is allowed to do, how priority is computed, and where the boundaries sit. Every
            number below comes from the running configuration.
          </p>
        </div>
        <div className="page-header-actions">
          <div className="updated-chip">
            <Clock3 size={14} aria-hidden="true" />
            <span>{health ? `Checked ${formatDateTime(health.time)}` : "Awaiting health check"}</span>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onRefresh} disabled={refreshing}>
            <RefreshCw size={15} className={refreshing ? "spin" : ""} aria-hidden="true" />
            Refresh
          </button>
          <a className="btn btn-ghost" href={apiDocsUrl()} target="_blank" rel="noreferrer">
            <BookOpen size={15} aria-hidden="true" />
            API docs
          </a>
          <a className="btn btn-ghost" href={exportDataUrl()} target="_blank" rel="noreferrer">
            <Download size={15} aria-hidden="true" />
            Export JSON
          </a>
        </div>
      </header>

      <section className="panel guardrail-hero">
        <div className="guardrail-hero-heading">
          <span className="guardrail-hero-icon">
            <ShieldCheck size={24} aria-hidden="true" />
          </span>
          <div>
            <span className="eyebrow">Hard safety boundary</span>
            <h2>Advisory triage only. Humans decide.</h2>
            <p>
              SafeSignal AI turns fragmented alerts into structured, reviewable records. It never dispatches
              emergency services, closes roads, or changes traffic infrastructure. The API reports these
              guarantees as enforced, not configurable.
            </p>
          </div>
          <span className="guardrail-verified">
            <CheckCircle2 size={14} aria-hidden="true" />
            Enforced by API
          </span>
        </div>

        <div className="guarantee-grid">
          <GuaranteeCard
            icon={<Ban size={18} />}
            title="No autonomous dispatch"
            copy="No fire, police, ambulance or tow request is sent from this system."
            tone="danger"
          />
          <GuaranteeCard
            icon={<Activity size={18} />}
            title="No traffic control"
            copy="Signals, barriers, gates and lane controls are never written to."
            tone="danger"
          />
          <GuaranteeCard
            icon={<Cpu size={18} />}
            title="LLM cannot set priority"
            copy="The model supplies facts and drafts. The scoring module owns the band."
            tone="warning"
          />
          <GuaranteeCard
            icon={<UserCheck size={18} />}
            title="Human review required"
            copy="Acknowledgement, response, resolution, merges and overrides are operator actions."
            tone="success"
          />
        </div>
      </section>

      <div className="system-grid">
        <section className="panel system-panel scoring-panel">
          <header className="panel-header">
            <div>
              <span className="eyebrow">Priority engine</span>
              <h2>Deterministic scoring</h2>
            </div>
            <span className="model-chip">
              <Scale size={13} aria-hidden="true" />
              v{config?.scoring.model_version ?? "—"}
            </span>
          </header>

          <p className="system-lede">
            A fixed weighted sum converts validated facts into a 0–100 score. No model, prompt or operator
            input changes the calculation silently; the original score is retained even after an override.
          </p>

          <div className="score-formula" aria-label="Scoring formula">
            <span>score</span>
            <em>=</em>
            <span>Σ (weight × normalised factor) × 100</span>
          </div>

          <div className="weight-list">
            {weights.map((weight) => (
              <div className="weight-row" key={weight.key}>
                <div className="weight-top">
                  <span className="weight-label">{weight.label}</span>
                  <span className="weight-value">{weight.percent}%</span>
                </div>
                <div className="weight-track" aria-hidden="true">
                  <span style={{ width: `${weight.percent}%` }} />
                </div>
              </div>
            ))}
            {!weights.length ? <p className="muted-copy">Scoring weights are unavailable while the API is offline.</p> : null}
          </div>

          <div className="band-scale" aria-label="Priority bands">
            {bands.map((band, index) => {
              const upper = index === 0 ? 100 : bands[index - 1].min - 1;
              return (
                <div className={`band-scale-item band-scale-${band.key.toLowerCase()}`} key={band.key}>
                  <span className="band-scale-code">{band.key}</span>
                  <span className="band-scale-label">{band.label}</span>
                  <span className="band-scale-range">
                    {band.min}–{upper}
                  </span>
                </div>
              );
            })}
            {!bands.length ? <span className="muted-copy">Band thresholds unavailable.</span> : null}
          </div>

          <div className="callout">
            <Scale size={16} aria-hidden="true" />
            <div>
              <strong>Critical-severity floor</strong>
              <p>
                An S1 assessment cannot score below {config?.scoring.critical_floor ?? 80}/100. The floor is a
                deterministic modifier, shown in the incident&apos;s score breakdown.
              </p>
            </div>
          </div>

          <button type="button" className="text-btn" onClick={onOpenQueue}>
            Inspect live scores in the queue
            <ArrowUpRight size={13} aria-hidden="true" />
          </button>
        </section>

        <section className="panel system-panel llm-panel">
          <header className="panel-header">
            <div>
              <span className="eyebrow">AI scope</span>
              <h2>Extraction &amp; drafting</h2>
            </div>
            <span className={`ai-mode-chip ${llmConfigured ? "is-live" : ""}`}>
              <Bot size={13} aria-hidden="true" />
              {llmConfigured ? "LLM configured" : "Rules only"}
            </span>
          </header>

          <div className="llm-status-card">
            <span className={`status-orb ${llmConfigured ? "is-on" : "is-off"}`} aria-hidden="true" />
            <div>
              <strong>
                {llmConfigured
                  ? "LLM-assisted extraction is available"
                  : llmEnabled
                    ? "LLM enabled but incomplete"
                    : "Deterministic rules are the active engine"}
              </strong>
              <p>
                {llmConfigured
                  ? "The model may add schema-validated facts when rules alone are uncertain. Invalid or unknown fields are discarded."
                  : "Extraction, validation, scoring, geocoding and duplicate checks all run without an external model. Drafts fall back to templates."}
              </p>
            </div>
          </div>

          <dl className="fact-list">
            <div className="fact-row">
              <dt>Model</dt>
              <dd>{llmEnabled ? (llmModel ?? "Configured") : "Not called"}</dd>
            </div>
            <div className="fact-row">
              <dt>Provider host</dt>
              <dd>{llmHost || "Local / not configured"}</dd>
            </div>
            <div className="fact-row">
              <dt>Temperature</dt>
              <dd>0.0 · structured JSON</dd>
            </div>
            <div className="fact-row">
              <dt>Priority authority</dt>
              <dd className="fact-strong">Deterministic scoring module</dd>
            </div>
            <div className="fact-row">
              <dt>On failure</dt>
              <dd>Rules extraction + template brief</dd>
            </div>
          </dl>

          <div className="scope-columns">
            <div className="scope-column scope-allow">
              <span className="scope-title">
                <CheckCircle2 size={13} aria-hidden="true" />
                May do
              </span>
              <ul>
                <li>Extract facts into a controlled schema</li>
                <li>Summarise the validated record</li>
                <li>Suggest draft checklist items</li>
              </ul>
            </div>
            <div className="scope-column scope-deny">
              <span className="scope-title">
                <Ban size={13} aria-hidden="true" />
                Cannot do
              </span>
              <ul>
                <li>Set or override priority</li>
                <li>Change status or merge records</li>
                <li>Dispatch, call out or control traffic</li>
              </ul>
            </div>
          </div>

          <p className="system-note">
            <ShieldCheck size={13} aria-hidden="true" />
            The model&apos;s purpose is fixed in configuration: {config?.llm.purpose ?? "extraction and drafting only."}
          </p>
        </section>

        <section className="panel system-panel dedupe-panel">
          <header className="panel-header">
            <div>
              <span className="eyebrow">Duplicate detection</span>
              <h2>Explainable matching</h2>
            </div>
            <span className="model-chip">
              <GitMerge size={13} aria-hidden="true" />
              deterministic
            </span>
          </header>

          <p className="system-lede">
            Nearby reports in a short time window are compared with lexical text overlap. The result is either a
            corroborating report, a human review suggestion, or no link at all.
          </p>

          <div className="threshold-grid">
            <div className="threshold-card">
              <span className="threshold-value">{dedupe ? `${Math.round(dedupe.radius_meters)} m` : "—"}</span>
              <span className="threshold-label">Search radius</span>
              <span className="threshold-note">Haversine distance between resolved locations.</span>
            </div>
            <div className="threshold-card">
              <span className="threshold-value">{dedupe ? `${Math.round(dedupe.window_minutes)} min` : "—"}</span>
              <span className="threshold-label">Time window</span>
              <span className="threshold-note">Compared against unresolved incidents only.</span>
            </div>
            <div className="threshold-card">
              <span className="threshold-value">
                {dedupe ? formatPercent(dedupe.review_threshold, true) : "—"}
              </span>
              <span className="threshold-label">Review threshold</span>
              <span className="threshold-note">At or above this score, a human decision is requested.</span>
            </div>
            <div className="threshold-card">
              <span className="threshold-value">
                {dedupe ? formatPercent(dedupe.auto_link_threshold, true) : "—"}
              </span>
              <span className="threshold-label">Corroboration threshold</span>
              <span className="threshold-note">High-confidence reports are attached automatically.</span>
            </div>
          </div>

          <div className="dedupe-flow">
            <div className="dedupe-step">
              <span>01</span>
              <p>
                Match at or above {dedupe ? formatPercent(dedupe.review_threshold, true) : "the review threshold"}{" "}
                with text similarity ≥{" "}
                {dedupe ? formatPercent(dedupe.min_text_similarity_for_review, true) : "—"} creates a{" "}
                <strong>review suggestion</strong>.
              </p>
            </div>
            <div className="dedupe-step">
              <span>02</span>
              <p>
                Match at or above {dedupe ? formatPercent(dedupe.auto_link_threshold, true) : "the auto-link threshold"}{" "}
                attaches the new report as <strong>corroboration</strong>. The incident record is not merged.
              </p>
            </div>
            <div className="dedupe-step">
              <span>03</span>
              <p>
                Merging two incident records always requires an operator decision, a reason trail and an audit
                event on both records.
              </p>
            </div>
          </div>
        </section>

        <section className="panel system-panel sources-panel">
          <header className="panel-header">
            <div>
              <span className="eyebrow">Inputs</span>
              <h2>Source reliability</h2>
            </div>
            <RadioTower size={17} className="panel-header-icon" aria-hidden="true" />
          </header>

          <p className="system-lede">
            Reliability is a fixed input to the score. It is not inferred by the LLM and it never changes at
            runtime.
          </p>

          <div className="source-reliability-list">
            {sources.map((source) => (
              <div className="source-reliability-row" key={source.key}>
                <div className="source-reliability-head">
                  <span>{source.label}</span>
                  <strong>{Math.round(source.reliability * 100)}%</strong>
                </div>
                <div className="reliability-track" aria-hidden="true">
                  <span style={{ width: `${Math.round(source.reliability * 100)}%` }} />
                </div>
              </div>
            ))}
            {!sources.length ? <p className="muted-copy">Source metadata is unavailable while the API is offline.</p> : null}
          </div>

          <div className="callout callout-muted">
            <Cpu size={16} aria-hidden="true" />
            <div>
              <strong>AI is an input, never an authority</strong>
              <p>
                LLM-provided flags are restricted to an allow-list. The scoring code reads only validated fields
                and fixed metadata.
              </p>
            </div>
          </div>
        </section>

        <section className="panel system-panel operations-panel">
          <header className="panel-header">
            <div>
              <span className="eyebrow">Operations</span>
              <h2>Runtime, persistence &amp; audit access</h2>
            </div>
            <span className={`connection-pill ${health ? "is-online" : "is-offline"}`}>
              <Activity size={13} aria-hidden="true" />
              {health ? "API healthy" : "API unreachable"}
            </span>
          </header>

          <div className="ops-grid">
            <div className="ops-card">
              <span className="ops-icon">
                <Database size={17} aria-hidden="true" />
              </span>
              <div>
                <span className="ops-label">Persistence</span>
                <strong>SQLite · local file</strong>
                <p>
                  {health?.database === "ok"
                    ? "Health check confirms the database is readable."
                    : "Database health is reported by the API health endpoint."}{" "}
                  Single-node MVP; no external queue or data warehouse.
                </p>
              </div>
            </div>

            <div className="ops-card">
              <span className="ops-icon">
                <FileJson size={17} aria-hidden="true" />
              </span>
              <div>
                <span className="ops-label">Audit export</span>
                <strong>{summary?.active_count ?? "—"} active records in scope</strong>
                <p>
                  The JSON export contains incidents, reports, score factors, duplicate decisions, checklists and
                  the append-only audit trail.
                </p>
                <a className="text-btn" href={exportDataUrl()} target="_blank" rel="noreferrer">
                  Download export
                  <ExternalLink size={12} aria-hidden="true" />
                </a>
              </div>
            </div>

            <div className="ops-card">
              <span className="ops-icon">
                <BookOpen size={17} aria-hidden="true" />
              </span>
              <div>
                <span className="ops-label">API contract</span>
                <strong>OpenAPI reference</strong>
                <p>
                  Endpoints, schemas, status codes and the operator header requirement are documented from the
                  live FastAPI app.
                </p>
                <a className="text-btn" href={apiDocsUrl()} target="_blank" rel="noreferrer">
                  Open API docs
                  <ExternalLink size={12} aria-hidden="true" />
                </a>
              </div>
            </div>

            <div className="ops-card">
              <span className="ops-icon">
                <ShieldCheck size={17} aria-hidden="true" />
              </span>
              <div>
                <span className="ops-label">Runtime</span>
                <strong>
                  {config?.app.name ?? "SafeSignal AI"} v{config?.app.version ?? health?.version ?? "—"}
                </strong>
                <p>
                  Environment: <code>{config?.app.environment ?? health?.environment ?? "unknown"}</code>. Demo
                  ingest is {config?.app.demo_enabled === false ? "disabled" : "enabled"}. No authentication in
                  this MVP.
                </p>
              </div>
            </div>
          </div>

          <div className="pilot-strip">
            <span className="pilot-strip-icon">
              <RadioTower size={16} aria-hidden="true" />
            </span>
            <div>
              <span className="ops-label">Pilot area</span>
              <strong>{config?.city.name ?? "Raipur District, Chhattisgarh"}</strong>
              <p>
                {config
                  ? `Bounding box ${config.city.bbox.min_lat.toFixed(3)}, ${config.city.bbox.min_lon.toFixed(3)} → ${config.city.bbox.max_lat.toFixed(3)}, ${config.city.bbox.max_lon.toFixed(3)} · centre ${config.city.center.lat.toFixed(4)}, ${config.city.center.lon.toFixed(4)}`
                  : "Location metadata is loaded from the API configuration."}
              </p>
            </div>
            <a className="btn btn-ghost btn-sm" href={exportDataUrl()} target="_blank" rel="noreferrer">
              <Download size={14} aria-hidden="true" />
              Export
            </a>
          </div>
        </section>

        <section className="panel system-panel limitations-panel">
          <header className="panel-header">
            <div>
              <span className="eyebrow">MVP boundary</span>
              <h2>Known limitations</h2>
            </div>
            <AlertTriangle size={17} className="panel-header-icon tone-warning" aria-hidden="true" />
          </header>

          <div className="limitation-list">
            <div className="limitation-row">
              <span className="limitation-icon">
                <AlertTriangle size={14} aria-hidden="true" />
              </span>
              <div>
                <strong>Simulated feeds, not city integrations</strong>
                <p>
                  Alerts are human-entered or generated by the demo simulator. There are no live CCTV, ANPR, IoT
                  or CAD integrations in this one-month build.
                </p>
              </div>
            </div>
            <div className="limitation-row">
              <span className="limitation-icon">
                <AlertTriangle size={14} aria-hidden="true" />
              </span>
              <div>
                <strong>Offline gazetteer</strong>
                <p>
                  Location resolution uses a small landmark list and a district centroid fallback. Approximate
                  locations must be verified by the operator.
                </p>
              </div>
            </div>
            <div className="limitation-row">
              <span className="limitation-icon">
                <AlertTriangle size={14} aria-hidden="true" />
              </span>
              <div>
                <strong>Lexical duplicate matching</strong>
                <p>
                  Similar wording in different languages or heavy paraphrasing can be missed. Suggestions are
                  advisory and never merge without a human.
                </p>
              </div>
            </div>
            <div className="limitation-row">
              <span className="limitation-icon">
                <AlertTriangle size={14} aria-hidden="true" />
              </span>
              <div>
                <strong>No authentication or roles</strong>
                <p>
                  The operator name is a locally stored audit label, not a verified identity. A production
                  deployment needs SSO, roles and request signing.
                </p>
              </div>
            </div>
            <div className="limitation-row">
              <span className="limitation-icon">
                <AlertTriangle size={14} aria-hidden="true" />
              </span>
              <div>
                <strong>Advisory, not operational truth</strong>
                <p>
                  Extraction can be wrong and confidence can be low. The interface surfaces uncertainty and
                  provenance so a human can challenge every record.
                </p>
              </div>
            </div>
          </div>

          <div className="limitations-foot">
            <ShieldCheck size={14} aria-hidden="true" />
            <span>
              SafeSignal AI is a triage decision-support prototype. It must not be used as the sole basis for an
              emergency response.
            </span>
          </div>
        </section>
      </div>
    </div>
  );
}

function GuaranteeCard({
  icon,
  title,
  copy,
  tone,
}: {
  icon: ReactNode;
  title: string;
  copy: string;
  tone: "danger" | "warning" | "success";
}) {
  return (
    <article className={`guarantee-card guarantee-${tone}`}>
      <span className="guarantee-icon">{icon}</span>
      <div>
        <strong>{title}</strong>
        <p>{copy}</p>
      </div>
      <span className="guarantee-state">
        <CheckCircle2 size={12} aria-hidden="true" />
        enforced
      </span>
    </article>
  );
}
