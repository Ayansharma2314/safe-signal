import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bot,
  Check,
  CheckCheck,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  Clock3,
  Copy,
  Cpu,
  FileText,
  GitMerge,
  ListChecks,
  Loader2,
  MapPin,
  RefreshCw,
  RotateCcw,
  Scale,
  ShieldCheck,
  Sparkles,
  UserRound,
  X,
} from "lucide-react";
import { api, ApiError } from "../api";
import type {
  AppConfig,
  ChecklistItem,
  DuplicateLink,
  FlagInfo,
  IncidentDetail,
  ToastKind,
} from "../types";
import {
  actionMeta,
  BAND_COLORS,
  clamp,
  formatDateTime,
  formatPercent,
  prettyJson,
  timeAgo,
} from "../utils";
import {
  ConfidencePill,
  FlagChip,
  PrecisionChip,
  PriorityBadge,
  SourceBadge,
  StatusBadge,
} from "./Badges";
import { MergeDialog, OverrideDialog, ReopenDialog, ResolveDialog } from "./IncidentDialogs";

type NotifyFn = (kind: ToastKind, title: string, message?: string) => void;
type TabKey = "triage" | "response" | "audit";
type DialogKind = "resolve" | "reopen" | "override" | null;

interface IncidentDrawerProps {
  incidentRef: string;
  operator: string;
  config: AppConfig | null;
  onClose: () => void;
  onMutated: () => void;
  onOpenRef: (ref: string) => void;
  onLocate: (ref: string) => void;
  notify: NotifyFn;
}

export function IncidentDrawer({
  incidentRef,
  operator,
  config,
  onClose,
  onMutated,
  onOpenRef,
  onLocate,
  notify,
}: IncidentDrawerProps) {
  const [detail, setDetail] = useState<IncidentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>("triage");
  const [busy, setBusy] = useState<string | null>(null);
  const [dialog, setDialog] = useState<DialogKind>(null);
  const [mergeLink, setMergeLink] = useState<DuplicateLink | null>(null);
  const mounted = useRef(true);
  const requestSequence = useRef(0);

  const load = useCallback(
    async (quiet = false) => {
      const sequence = ++requestSequence.current;
      if (!quiet) {
        setLoading(true);
        setDetail(null);
      }
      setError(null);
      try {
        const next = await api.getIncident(incidentRef);
        if (mounted.current && sequence === requestSequence.current) {
          setDetail(next.incident);
          setTab("triage");
        }
      } catch (caught) {
        if (mounted.current && sequence === requestSequence.current) {
          setError(caught instanceof ApiError ? caught.message : "The incident could not be loaded.");
        }
      } finally {
        if (mounted.current && sequence === requestSequence.current && !quiet) setLoading(false);
      }
    },
    [incidentRef],
  );

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => {
      mounted.current = false;
    };
  }, [load]);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !dialog && !mergeLink) onClose();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [dialog, mergeLink, onClose]);

  async function acknowledge() {
    if (!detail) return;
    setBusy("ack");
    try {
      const response = await api.updateStatus(detail.ref, "acknowledged", operator);
      setDetail(response.incident);
      onMutated();
      notify("success", "Incident acknowledged", `${detail.ref} is now acknowledged in the audit trail.`);
    } catch (caught) {
      notify("error", "Could not acknowledge", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function startResponse() {
    if (!detail) return;
    setBusy("respond");
    try {
      const response = await api.updateStatus(detail.ref, "in_progress", operator);
      setDetail(response.incident);
      onMutated();
      notify("success", "Response coordination started", "No resources were dispatched by the system.");
    } catch (caught) {
      notify("error", "Could not start response", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function resolve(code: string, note: string) {
    if (!detail) return;
    setBusy("resolve");
    try {
      const response = await api.resolve(detail.ref, code, note, operator);
      setDetail(response.incident);
      setDialog(null);
      onMutated();
      notify("success", "Incident resolved", "Resolution and note were written to the audit trail.");
    } catch (caught) {
      notify("error", "Could not resolve incident", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function reopen(note: string) {
    if (!detail) return;
    setBusy("reopen");
    try {
      const response = await api.reopen(detail.ref, note, operator);
      setDetail(response.incident);
      setDialog(null);
      onMutated();
      notify("success", "Incident reopened", "The previous resolution is retained in the audit detail.");
    } catch (caught) {
      notify("error", "Could not reopen incident", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function overridePriority(band: IncidentDetail["priority"]["effective_band"], reason: string) {
    if (!detail) return;
    setBusy("override");
    try {
      const response = await api.overridePriority(detail.ref, band, reason, operator);
      setDetail(response.incident);
      setDialog(null);
      onMutated();
      notify("success", `Priority override applied · ${band}`, "The original deterministic score remains visible.");
    } catch (caught) {
      notify("error", "Could not override priority", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function clearOverride() {
    if (!detail) return;
    setBusy("clear-override");
    try {
      const response = await api.clearPriorityOverride(detail.ref, operator);
      setDetail(response.incident);
      onMutated();
      notify("success", "Override cleared", `Deterministic band ${response.incident.priority.band} restored.`);
    } catch (caught) {
      notify("error", "Could not clear override", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function draftBrief() {
    if (!detail) return;
    setBusy("brief");
    try {
      const response = await api.generateBrief(detail.ref, operator);
      setDetail(response.incident);
      setTab("response");
      onMutated();
      const source = response.incident.ai_brief?.source === "llm" ? "LLM-assisted" : "template";
      notify("success", `${capitalize(source)} brief drafted`, "Review every checklist item before approving it.");
    } catch (caught) {
      notify("error", "Could not draft brief", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function updateChecklist(item: ChecklistItem, status: ChecklistItem["status"]) {
    if (!detail) return;
    setBusy(`check-${item.id}`);
    try {
      const response = await api.updateChecklist(detail.ref, item, status, operator);
      setDetail(response.incident);
      onMutated();
      const messages: Record<ChecklistItem["status"], string> = {
        suggested: "Checklist item returned to suggested.",
        approved: "Checklist item approved.",
        done: "Checklist item completed.",
      };
      notify("success", "Checklist updated", messages[status]);
    } catch (caught) {
      notify("error", "Could not update checklist", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function addChecklist(label: string, itemDetail: string): Promise<boolean> {
    if (!detail) return false;
    setBusy("add-check");
    try {
      const response = await api.addChecklist(detail.ref, label, itemDetail, operator);
      setDetail(response.incident);
      onMutated();
      notify("success", "Checklist item added", "Added as an operator-approved item.");
      return true;
    } catch (caught) {
      notify("error", "Could not add checklist item", errorMessage(caught));
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function rejectDuplicate(link: DuplicateLink) {
    if (!detail) return;
    setBusy(`duplicate-${link.id}`);
    try {
      const response = await api.decideDuplicate(detail.ref, link.id, "reject", operator);
      setDetail(response.incident);
      onMutated();
      notify("success", "Duplicate suggestion rejected", "Both incidents remain independent and traceable.");
    } catch (caught) {
      notify("error", "Could not reject duplicate", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function confirmMerge() {
    if (!detail || !mergeLink) return;
    setBusy("merge");
    try {
      const response = await api.decideDuplicate(detail.ref, mergeLink.id, "accept", operator);
      setMergeLink(null);
      onMutated();
      if (mergeLink.direction === "outgoing") {
        notify("success", "Duplicate merged", `${detail.ref} was merged into ${response.incident.ref}.`);
        onOpenRef(response.incident.ref);
      } else {
        setDetail(response.incident);
        notify("success", "Duplicate merged", "The corroborating record was absorbed into this incident.");
      }
    } catch (caught) {
      notify("error", "Could not merge duplicate", errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function copyRef() {
    if (!detail) return;
    try {
      await navigator.clipboard.writeText(detail.ref);
      notify("info", "Reference copied", detail.ref);
    } catch {
      notify("warning", "Clipboard unavailable", `Reference: ${detail.ref}`);
    }
  }

  const tabs = useMemo(
    () => [
      { key: "triage" as const, label: "Triage" },
      { key: "response" as const, label: "Response", count: detail?.checklist?.length || undefined },
      { key: "audit" as const, label: "Audit", count: detail?.audit?.length || undefined },
    ],
    [detail],
  );

  return (
    <>
      {createPortal(
        <div
          className="drawer-overlay"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) onClose();
          }}
        >
          <aside
            className="drawer"
            role="dialog"
            aria-modal="true"
            aria-label={detail ? `${detail.ref}: ${detail.title}` : `Incident ${incidentRef}`}
            onMouseDown={(event) => event.stopPropagation()}
          >
            {loading ? (
              <DrawerSkeleton incidentRef={incidentRef} onClose={onClose} />
            ) : error || !detail ? (
              <div className="drawer-error">
                <div className="drawer-header">
                  <div className="drawer-ref-line">
                    <span className="mono-ref">{incidentRef}</span>
                    <button type="button" className="icon-btn" onClick={onClose} aria-label="Close incident">
                      <X size={18} aria-hidden="true" />
                    </button>
                  </div>
                </div>
                <div className="drawer-error-body">
                  <span className="error-orb">
                    <AlertTriangle size={24} aria-hidden="true" />
                  </span>
                  <h2>Unable to load incident</h2>
                  <p>{error ?? "The incident record is no longer available."}</p>
                  <div className="drawer-error-actions">
                    <button type="button" className="btn btn-ghost" onClick={onClose}>
                      Close
                    </button>
                    <button type="button" className="btn btn-primary" onClick={() => void load()}>
                      <RefreshCw size={15} aria-hidden="true" />
                      Retry
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <>
                <header className="drawer-header">
                  <div className="drawer-ref-line">
                    <span className="mono-ref">{detail.ref}</span>
                    <button type="button" className="icon-btn copy-ref" onClick={() => void copyRef()} title="Copy reference">
                      <Copy size={14} aria-hidden="true" />
                    </button>
                    <span className="drawer-ref-sep">/</span>
                    <span className="drawer-source-inline">{detail.source.label}</span>
                    <button
                      type="button"
                      className="icon-btn drawer-close"
                      onClick={onClose}
                      aria-label="Close incident"
                    >
                      <X size={18} aria-hidden="true" />
                    </button>
                  </div>

                  <div className="drawer-title-row">
                    <div>
                      <h2>{detail.title}</h2>
                      <div className="drawer-subline">
                        <StatusBadge status={detail.status} label={detail.status_label} />
                        <span className="sub-sep">·</span>
                        <span>{detail.category_label}</span>
                        <span className="sub-sep">·</span>
                        <span title={formatDateTime(detail.created_at)}>{timeAgo(detail.created_at)}</span>
                      </div>
                    </div>
                    <PriorityBadge
                      band={detail.priority.effective_band}
                      score={detail.priority.score}
                      showLabel
                      overridden={detail.priority.overridden}
                    />
                  </div>

                  {detail.merged_into ? (
                    <button
                      type="button"
                      className="merged-banner"
                      onClick={() => onOpenRef(detail.merged_into!.ref)}
                    >
                      <GitMerge size={15} aria-hidden="true" />
                      <span>
                        Merged into <strong>{detail.merged_into.ref}</strong>
                      </span>
                      <ArrowUpRight size={14} aria-hidden="true" />
                    </button>
                  ) : null}
                </header>

                <nav className="drawer-tabs" aria-label="Incident detail sections">
                  {tabs.map((item) => (
                    <button
                      type="button"
                      key={item.key}
                      className={`drawer-tab ${tab === item.key ? "is-active" : ""}`}
                      onClick={() => setTab(item.key)}
                      aria-current={tab === item.key ? "page" : undefined}
                    >
                      {item.label}
                      {item.count ? <span>{item.count}</span> : null}
                    </button>
                  ))}
                </nav>

                <div className="drawer-body">
                  {tab === "triage" ? (
                    <TriageTab
                      detail={detail}
                      busy={busy}
                      onLocate={() => onLocate(detail.ref)}
                      onOpenOverride={() => setDialog("override")}
                      onClearOverride={() => void clearOverride()}
                    />
                  ) : null}
                  {tab === "response" ? (
                    <ResponseTab
                      detail={detail}
                      busy={busy}
                      onDraftBrief={() => void draftBrief()}
                      onChecklistStatus={(item, status) => void updateChecklist(item, status)}
                      onAddChecklist={addChecklist}
                      onRejectDuplicate={(link) => void rejectDuplicate(link)}
                      onMergeDuplicate={(link) => setMergeLink(link)}
                    />
                  ) : null}
                  {tab === "audit" ? <AuditTab detail={detail} /> : null}
                </div>

                <footer className="drawer-footer">
                  <div className="drawer-footer-note">
                    <ShieldCheck size={14} aria-hidden="true" />
                    Human actions are audited. No dispatch or traffic control.
                  </div>
                  <div className="drawer-actions">
                    {detail.status === "new" ? (
                      <button
                        type="button"
                        className="btn btn-ghost"
                        onClick={() => void acknowledge()}
                        disabled={Boolean(busy)}
                      >
                        {busy === "ack" ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Check size={15} aria-hidden="true" />}
                        Acknowledge
                      </button>
                    ) : null}

                    {detail.status === "new" || detail.status === "acknowledged" ? (
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => void startResponse()}
                        disabled={Boolean(busy)}
                      >
                        {busy === "respond" ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Activity size={15} aria-hidden="true" />}
                        Start response
                      </button>
                    ) : null}

                    {detail.status === "new" || detail.status === "acknowledged" || detail.status === "in_progress" ? (
                      <button type="button" className="btn btn-success-outline" onClick={() => setDialog("resolve")} disabled={Boolean(busy)}>
                        <CheckCheck size={15} aria-hidden="true" />
                        Resolve
                      </button>
                    ) : null}

                    {detail.status === "resolved" ? (
                      <button type="button" className="btn btn-primary" onClick={() => setDialog("reopen")} disabled={Boolean(busy)}>
                        <RotateCcw size={15} aria-hidden="true" />
                        Reopen
                      </button>
                    ) : null}

                    {detail.status === "merged" ? (
                      <button type="button" className="btn btn-ghost" onClick={onClose}>
                        Close
                      </button>
                    ) : null}
                  </div>
                </footer>
              </>
            )}
          </aside>
        </div>,
        document.body,
      )}

      {detail && dialog === "resolve" ? (
        <ResolveDialog
          refCode={detail.ref}
          codes={config?.taxonomy.resolution_codes ?? []}
          busy={busy === "resolve"}
          onClose={() => setDialog(null)}
          onSubmit={(code, note) => void resolve(code, note)}
        />
      ) : null}

      {detail && dialog === "reopen" ? (
        <ReopenDialog
          refCode={detail.ref}
          busy={busy === "reopen"}
          onClose={() => setDialog(null)}
          onSubmit={(note) => void reopen(note)}
        />
      ) : null}

      {detail && dialog === "override" ? (
        <OverrideDialog
          refCode={detail.ref}
          computedBand={detail.priority.band}
          currentOverride={detail.priority.override_band}
          busy={busy === "override"}
          onClose={() => setDialog(null)}
          onSubmit={(band, reason) => void overridePriority(band, reason)}
        />
      ) : null}

      {detail && mergeLink ? (
        <MergeDialog
          link={mergeLink}
          incidentRef={detail.ref}
          busy={busy === "merge"}
          onClose={() => setMergeLink(null)}
          onConfirm={() => void confirmMerge()}
        />
      ) : null}
    </>
  );
}

function DrawerSkeleton({ incidentRef, onClose }: { incidentRef: string; onClose: () => void }) {
  return (
    <div className="drawer-skeleton">
      <div className="drawer-header">
        <div className="drawer-ref-line">
          <span className="mono-ref">{incidentRef}</span>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close incident">
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <span className="skeleton skeleton-line skeleton-title" />
        <span className="skeleton skeleton-line skeleton-sub" />
      </div>
      <div className="drawer-body">
        <span className="skeleton skeleton-block" />
        <span className="skeleton skeleton-block skeleton-block-tall" />
        <span className="skeleton skeleton-block" />
      </div>
    </div>
  );
}

function TriageTab({
  detail,
  busy,
  onLocate,
  onOpenOverride,
  onClearOverride,
}: {
  detail: IncidentDetail;
  busy: string | null;
  onLocate: () => void;
  onOpenOverride: () => void;
  onClearOverride: () => void;
}) {
  const priority = detail.priority;
  const breakdown = detail.score_breakdown;
  const bandColor = BAND_COLORS[priority.effective_band] ?? BAND_COLORS.P4;
  const ringStyle = {
    "--band-color": bandColor,
    "--score-angle": `${clamp(priority.score, 0, 100) * 3.6}deg`,
  } as CSSProperties;

  return (
    <div className="drawer-tab-content">
      <p className="incident-summary">{detail.summary || "No summary was extracted from the source report."}</p>

      <section className="detail-section priority-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Deterministic priority</span>
            <h3>Why this incident scored {priority.score}</h3>
          </div>
          <span className="model-chip">
            <Scale size={13} aria-hidden="true" />
            v{breakdown.model_version}
          </span>
        </div>

        <div className="priority-hero">
          <div className="score-ring" style={ringStyle} aria-label={`${priority.score} out of 100`}>
            <div className="score-ring-inner">
              <strong>{priority.score}</strong>
              <span>/100</span>
            </div>
          </div>
          <div className="priority-hero-copy">
            <div className="priority-hero-band">
              <PriorityBadge band={priority.band} showLabel />
              <span className="priority-hero-caption">computed band</span>
              {priority.overridden ? (
                <span className="priority-hero-caption">
                  effective <strong>{priority.effective_band}</strong>
                </span>
              ) : null}
            </div>
            <p>{breakdown.explanation}</p>
          </div>
        </div>

        <div className="factor-list">
          {breakdown.factors.map((factor) => (
            <div className="factor-row" key={factor.key}>
              <div className="factor-copy">
                <span>{factor.label}</span>
                <em>{factor.evidence}</em>
              </div>
              <div className="factor-track" aria-hidden="true">
                <span
                  className="factor-fill"
                  style={{ width: `${clamp(factor.raw, 0, 1) * 100}%`, background: bandColor }}
                />
              </div>
              <div className="factor-points">
                <strong>{factor.points.toFixed(1)}</strong>
                <span>pts</span>
                <small>{formatPercent(factor.weight, true)} weight</small>
              </div>
            </div>
          ))}
        </div>

        {breakdown.modifiers.length ? (
          <div className="modifier-list">
            {breakdown.modifiers.map((modifier) => (
              <div className="modifier-row" key={modifier.key}>
                <AlertTriangle size={14} aria-hidden="true" />
                <div>
                  <strong>{modifier.label}</strong>
                  <span>{modifier.detail}</span>
                </div>
                <span className="modifier-points">+{modifier.points.toFixed(1)} pts</span>
              </div>
            ))}
          </div>
        ) : null}

        {priority.overridden ? (
          <div className="override-note">
            <div>
              <span className="override-label">
                <Scale size={13} aria-hidden="true" />
                Operator override · effective band {priority.effective_band}
              </span>
              <p>{priority.override_reason}</p>
              <small>
                {priority.override_by ?? "Operator"} · {formatDateTime(priority.override_at)}
              </small>
            </div>
            <button type="button" className="text-btn" onClick={onClearOverride} disabled={busy === "clear-override"}>
              {busy === "clear-override" ? <Loader2 size={13} className="spin" aria-hidden="true" /> : <RotateCcw size={13} aria-hidden="true" />}
              Clear override
            </button>
          </div>
        ) : (
          <button type="button" className="text-btn override-trigger" onClick={onOpenOverride}>
            <Scale size={14} aria-hidden="true" />
            Override priority with a documented reason
          </button>
        )}
      </section>

      <section className="detail-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Validated facts</span>
            <h3>Incident record</h3>
          </div>
          <ConfidencePill score={detail.confidence.score} label={detail.confidence.label} />
        </div>
        <div className="meta-grid">
          <MetaItem label="Category" value={detail.category_label} sub={`${detail.category_short} · ${detail.severity}-${detail.severity_label}`} />
          <MetaItem
            label="Source"
            value={<SourceBadge source={detail.source.key} label={detail.source.label} />}
            sub={`${formatPercent(detail.source.reliability, true)} source reliability · ${detail.report_count} report${detail.report_count === 1 ? "" : "s"}`}
          />
          <MetaItem
            label="Confidence"
            value={`${detail.confidence.score}% ${detail.confidence.label}`}
            sub={
              detail.confidence.low_confidence_fields.length
                ? `Gaps: ${detail.confidence.low_confidence_fields.join(", ")}`
                : "No low-confidence fields flagged"
            }
          />
          <MetaItem
            label="People affected"
            value={detail.people.label}
            sub={
              [
                detail.people.count != null ? `${detail.people.count} reported` : null,
                detail.people.trapped ? "Trapped" : null,
                detail.people.injuries_reported ? "Injuries reported" : null,
              ]
                .filter(Boolean)
                .join(" · ") || "No explicit count"
            }
          />
          <MetaItem
            label="Location"
            value={detail.location.label}
            sub={
              <span className="meta-inline">
                <PrecisionChip precision={detail.location.precision} />
                <span>{detail.location.confidence}% confidence</span>
                <button type="button" className="text-btn text-btn-inline" onClick={onLocate}>
                  <MapPin size={12} aria-hidden="true" />
                  View on map
                </button>
              </span>
            }
            wide
          />
          <MetaItem
            label="Time"
            value={formatDateTime(detail.occurred_at)}
            sub={detail.occurred_at ? `Reported ${formatDateTime(detail.reported_at)}` : "Occurrence time not stated in the report"}
          />
          <MetaItem
            label="Corroboration"
            value={`${detail.corroboration_count} report${detail.corroboration_count === 1 ? "" : "s"}`}
            sub={
              detail.duplicate_suggestions
                ? `${detail.duplicate_suggestions} duplicate review${detail.duplicate_suggestions === 1 ? "" : "s"} pending`
                : "No pending duplicate reviews"
            }
          />
        </div>

        {detail.location.notes.length ? (
          <ul className="location-notes">
            {detail.location.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        ) : null}
      </section>

      <section className="detail-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Safety signals</span>
            <h3>Flags raised from the report</h3>
          </div>
          <span className="section-count">{detail.flags.length}</span>
        </div>
        {detail.flags.length ? (
          <div className="flag-list">
            {detail.flags.map((flag: FlagInfo) => (
              <FlagChip key={flag.key} flag={flag} />
            ))}
          </div>
        ) : (
          <p className="muted-copy">No safety flags were raised by the rule engine or the configured LLM.</p>
        )}
        {detail.hazards.length ? (
          <div className="hazard-row">
            <span className="meta-label">Hazards</span>
            {detail.hazards.map((hazard) => (
              <span className="hazard-chip" key={hazard}>
                <AlertTriangle size={12} aria-hidden="true" />
                {hazard}
              </span>
            ))}
          </div>
        ) : null}
        {detail.flags.some((flag) => flag.evidence) ? (
          <dl className="evidence-list">
            {detail.flags
              .filter((flag) => flag.evidence)
              .map((flag) => (
                <div key={flag.key}>
                  <dt>{flag.label}</dt>
                  <dd>“{flag.evidence}”</dd>
                </div>
              ))}
          </dl>
        ) : null}
      </section>

      <ExtractionSection detail={detail} />

      <section className="detail-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Evidence</span>
            <h3>Source reports</h3>
          </div>
          <span className="section-count">{detail.reports.length}</span>
        </div>
        <div className="report-list">
          {detail.reports.map((report) => (
            <article className="report-card" key={report.id}>
              <div className="report-head">
                <div className="report-source">
                  <SourceBadge source={report.source} label={report.source_label} />
                  {report.reporter ? <span>{report.reporter}</span> : null}
                </div>
                <span>{formatDateTime(report.received_at)}</span>
              </div>
              <p>{report.raw_text}</p>
              <div className="report-foot">
                <span>{report.extraction_method} extraction</span>
                <span>{report.confidence}% extraction confidence</span>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}

function MetaItem({
  label,
  value,
  sub,
  wide = false,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className={`meta-item ${wide ? "is-wide" : ""}`}>
      <span className="meta-label">{label}</span>
      <span className="meta-value">{value}</span>
      {sub ? <span className="meta-sub">{sub}</span> : null}
    </div>
  );
}

function ExtractionSection({ detail }: { detail: IncidentDetail }) {
  const extraction = detail.extraction;
  const methodLabels: Record<string, string> = {
    rules: "Deterministic rules",
    llm: "Rules + LLM extraction",
    llm_fallback: "Rules · LLM fallback",
  };
  return (
    <section className="detail-section">
      <div className="section-heading">
        <div>
          <span className="eyebrow">AI provenance</span>
          <h3>Extraction record</h3>
        </div>
        <span className={`method-badge method-${extraction.method}`}>
          <Cpu size={13} aria-hidden="true" />
          {methodLabels[extraction.method] ?? extraction.method}
        </span>
      </div>
      <div className="provenance-grid">
        <div>
          <span className="meta-label">Engine</span>
          <strong>{methodLabels[extraction.method] ?? extraction.method}</strong>
        </div>
        <div>
          <span className="meta-label">Model</span>
          <strong>{extraction.model ?? "Not called"}</strong>
        </div>
        <div>
          <span className="meta-label">Category source</span>
          <strong>{extraction.category_source}</strong>
        </div>
        <div>
          <span className="meta-label">Latency</span>
          <strong>{extraction.latency_ms != null ? `${extraction.latency_ms} ms` : "—"}</strong>
        </div>
      </div>
      {extraction.fallback_reason ? (
        <div className="inline-notice inline-notice-warning">
          <AlertTriangle size={15} aria-hidden="true" />
          <span>LLM fallback: {extraction.fallback_reason}</span>
        </div>
      ) : null}
      {extraction.uncertainties.length ? (
        <div className="uncertainty-block">
          <span className="meta-label">Explicit uncertainties</span>
          <ul>
            {extraction.uncertainties.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {extraction.signal_details.length ? (
        <div className="signal-detail-list">
          {extraction.signal_details.map((signal) => (
            <div className="signal-detail" key={`${signal.flag}-${signal.evidence}`}>
              <span className="signal-flag">{signal.label}</span>
              <span className="signal-evidence">“{signal.evidence}”</span>
              <span className={`signal-source signal-source-${signal.source}`}>
                {signal.source === "llm" ? "LLM" : "Rule"}
              </span>
            </div>
          ))}
        </div>
      ) : null}
      {extraction.ignored_fields.length ? (
        <p className="muted-copy ignored-note">
          Ignored model fields: <code>{extraction.ignored_fields.join(", ")}</code>
        </p>
      ) : null}
    </section>
  );
}

function ResponseTab({
  detail,
  busy,
  onDraftBrief,
  onChecklistStatus,
  onAddChecklist,
  onRejectDuplicate,
  onMergeDuplicate,
}: {
  detail: IncidentDetail;
  busy: string | null;
  onDraftBrief: () => void;
  onChecklistStatus: (item: ChecklistItem, status: ChecklistItem["status"]) => void;
  onAddChecklist: (label: string, detail: string) => Promise<boolean>;
  onRejectDuplicate: (link: DuplicateLink) => void;
  onMergeDuplicate: (link: DuplicateLink) => void;
}) {
  const brief = detail.ai_brief;
  const done = detail.checklist.filter((item) => item.status === "done").length;
  const approved = detail.checklist.filter((item) => item.status === "approved").length;
  const checklistProgress = detail.checklist.length ? Math.round((done / detail.checklist.length) * 100) : 0;
  const links = [...detail.duplicate_links, ...detail.incoming_duplicates].sort((left, right) => {
    if (left.status === "suggested" && right.status !== "suggested") return -1;
    if (right.status === "suggested" && left.status !== "suggested") return 1;
    return right.score - left.score;
  });
  const pendingDuplicates = links.filter((link) => link.status === "suggested").length;

  return (
    <div className="drawer-tab-content">
      <section className="detail-section brief-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Advisory draft</span>
            <h3>Operator brief</h3>
          </div>
          <span className={`ai-source-badge ${brief?.source === "llm" ? "is-llm" : ""}`}>
            {brief ? (
              brief.source === "llm" ? (
                <Bot size={13} aria-hidden="true" />
              ) : (
                <FileText size={13} aria-hidden="true" />
              )
            ) : (
              <FileText size={13} aria-hidden="true" />
            )}
            {brief ? (brief.source === "llm" ? "LLM draft" : "Template draft") : "Not drafted"}
          </span>
        </div>

        {brief ? (
          <>
            <p className="brief-summary">{brief.summary}</p>
            {brief.uncertainties.length ? (
              <div className="uncertainty-block">
                <span className="meta-label">Uncertainties to confirm</span>
                <ul>
                  {brief.uncertainties.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            {brief.error ? (
              <div className="inline-notice inline-notice-warning">
                <AlertTriangle size={15} aria-hidden="true" />
                <span>Draft fallback: {brief.error}</span>
              </div>
            ) : null}
            <div className="brief-meta">
              <span>Generated {formatDateTime(brief.generated_at)}</span>
              <span>By {brief.generated_by}</span>
              {brief.model ? <span>Model {brief.model}</span> : null}
              <span>Prompt {brief.prompt_version}</span>
            </div>
            <div className="brief-disclaimer">
              <ShieldCheck size={14} aria-hidden="true" />
              <span>{brief.disclaimer}</span>
            </div>
          </>
        ) : (
          <div className="brief-empty">
            <span className="brief-empty-icon">
              <Sparkles size={20} aria-hidden="true" />
            </span>
            <div>
              <strong>No brief drafted yet</strong>
              <p>
                Generate a concise summary and draft checklist from the validated record. The draft is always
                advisory and never approves itself.
              </p>
            </div>
          </div>
        )}

        <button type="button" className="btn btn-secondary btn-sm" onClick={onDraftBrief} disabled={Boolean(busy)}>
          {busy === "brief" ? <Loader2 size={14} className="spin" aria-hidden="true" /> : <Sparkles size={14} aria-hidden="true" />}
          {brief ? "Regenerate draft" : "Draft operator brief"}
        </button>
      </section>

      <section className="detail-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Human approval required</span>
            <h3>Response checklist</h3>
          </div>
          <span className="checklist-counter">
            {done}/{detail.checklist.length} done
          </span>
        </div>
        {detail.checklist.length ? (
          <>
            <div className="checklist-progress" aria-hidden="true">
              <span style={{ width: `${checklistProgress}%` }} />
            </div>
            <p className="checklist-progress-copy">
              {approved} approved · {detail.checklist.length - done - approved} awaiting review
            </p>
            <div className="checklist">
              {detail.checklist.map((item) => (
                <ChecklistRow
                  key={item.id}
                  item={item}
                  busy={busy === `check-${item.id}`}
                  disabled={Boolean(busy)}
                  onStatus={onChecklistStatus}
                />
              ))}
            </div>
          </>
        ) : (
          <p className="muted-copy">
            No checklist items yet. Draft a brief for suggestions, or add a human-authored item below.
          </p>
        )}
        <ChecklistAddForm busy={busy === "add-check"} disabled={Boolean(busy)} onAdd={onAddChecklist} />
      </section>

      <section className="detail-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">Duplicate detection</span>
            <h3>Review suggestions</h3>
          </div>
          <span className="section-count">{pendingDuplicates} pending</span>
        </div>
        {links.length ? (
          <div className="duplicate-list">
            {links.map((link) => (
              <DuplicateCard
                key={link.id}
                link={link}
                busy={busy === `duplicate-${link.id}` || busy === "merge"}
                disabled={Boolean(busy)}
                onReject={() => onRejectDuplicate(link)}
                onMerge={() => onMergeDuplicate(link)}
              />
            ))}
          </div>
        ) : (
          <p className="muted-copy">No duplicate candidates were found within the configured distance and time window.</p>
        )}
      </section>
    </div>
  );
}

function ChecklistRow({
  item,
  busy,
  disabled,
  onStatus,
}: {
  item: ChecklistItem;
  busy: boolean;
  disabled: boolean;
  onStatus: (item: ChecklistItem, status: ChecklistItem["status"]) => void;
}) {
  return (
    <article className={`checklist-item status-${item.status}`}>
      <span className={`check-state check-${item.status}`}>
        {item.status === "done" ? (
          <CheckCheck size={14} aria-hidden="true" />
        ) : item.status === "approved" ? (
          <Check size={14} aria-hidden="true" />
        ) : (
          <span />
        )}
      </span>
      <div className="check-copy">
        <div className="check-title-line">
          <strong>{item.label}</strong>
          <span className={`check-source source-${item.source}`}>{item.source === "llm" ? "AI suggestion" : item.source === "operator" ? "Operator" : "Template"}</span>
        </div>
        {item.detail ? <p>{item.detail}</p> : null}
        <div className="check-actions">
          {item.status === "suggested" ? (
            <button type="button" className="btn btn-xs btn-secondary" onClick={() => onStatus(item, "approved")} disabled={disabled}>
              {busy ? <Loader2 size={12} className="spin" aria-hidden="true" /> : <Check size={12} aria-hidden="true" />}
              Approve
            </button>
          ) : null}
          {item.status === "approved" ? (
            <>
              <button type="button" className="btn btn-xs btn-success-outline" onClick={() => onStatus(item, "done")} disabled={disabled}>
                {busy ? <Loader2 size={12} className="spin" aria-hidden="true" /> : <CheckCheck size={12} aria-hidden="true" />}
                Mark done
              </button>
              <button type="button" className="text-btn text-btn-small" onClick={() => onStatus(item, "suggested")} disabled={disabled}>
                Return to suggested
              </button>
            </>
          ) : null}
          {item.status === "done" ? (
            <button type="button" className="text-btn text-btn-small" onClick={() => onStatus(item, "suggested")} disabled={disabled}>
              Reopen item
            </button>
          ) : null}
        </div>
      </div>
    </article>
  );
}

function ChecklistAddForm({
  busy,
  disabled,
  onAdd,
}: {
  busy: boolean;
  disabled: boolean;
  onAdd: (label: string, detail: string) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [detail, setDetail] = useState("");

  async function submit() {
    if (label.trim().length < 3) return;
    const success = await onAdd(label.trim(), detail.trim());
    if (success) {
      setLabel("");
      setDetail("");
      setOpen(false);
    }
  }

  if (!open) {
    return (
      <button type="button" className="add-check-button" onClick={() => setOpen(true)} disabled={disabled}>
        <ClipboardList size={14} aria-hidden="true" />
        Add an operator checklist item
      </button>
    );
  }

  return (
    <div className="add-check-form">
      <div className="form-grid two">
        <label className="field">
          <span className="field-label">Item</span>
          <input
            className="input"
            maxLength={120}
            placeholder="e.g. Confirm detour with transport operations"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            autoFocus
          />
        </label>
        <label className="field">
          <span className="field-label">Detail <span className="optional">optional</span></span>
          <input
            className="input"
            maxLength={300}
            placeholder="What evidence or owner should be recorded?"
            value={detail}
            onChange={(event) => setDetail(event.target.value)}
          />
        </label>
      </div>
      <div className="add-check-actions">
        <button type="button" className="text-btn text-btn-small" onClick={() => setOpen(false)} disabled={busy}>
          Cancel
        </button>
        <button type="button" className="btn btn-xs btn-primary" onClick={() => void submit()} disabled={busy || label.trim().length < 3}>
          {busy ? <Loader2 size={12} className="spin" aria-hidden="true" /> : <Check size={12} aria-hidden="true" />}
          Add item
        </button>
      </div>
    </div>
  );
}

function DuplicateCard({
  link,
  busy,
  disabled,
  onReject,
  onMerge,
}: {
  link: DuplicateLink;
  busy: boolean;
  disabled: boolean;
  onReject: () => void;
  onMerge: () => void;
}) {
  const pending = link.status === "suggested";
  const outgoing = link.direction === "outgoing";
  return (
    <article className={`duplicate-card ${pending ? "is-pending" : ""}`}>
      <div className="duplicate-top">
        <span className={`duplicate-direction direction-${link.direction}`}>
          <Copy size={12} aria-hidden="true" />
          {outgoing ? "This incident may duplicate" : "May duplicate this incident"}
        </span>
        <span className={`duplicate-status duplicate-${link.status}`}>{link.status}</span>
      </div>
      <div className="duplicate-main">
        <div>
          <div className="duplicate-other-ref">{link.other?.ref ?? "Unknown incident"}</div>
          <strong>{link.other?.title ?? "Related record no longer available"}</strong>
          <div className="duplicate-other-meta">
            {link.other?.location_label ? (
              <span>
                <MapPin size={12} aria-hidden="true" />
                {link.other.location_label}
              </span>
            ) : null}
            {link.other?.status_label ? <span>{link.other.status_label}</span> : null}
          </div>
        </div>
        <div className="duplicate-score" title="Deterministic duplicate score">
          <strong>{link.score_percent}%</strong>
          <span>match</span>
          <div className="duplicate-score-track">
            <span style={{ width: `${link.score_percent}%` }} />
          </div>
        </div>
      </div>
      <ul className="duplicate-reasons">
        {link.reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      {pending ? (
        <div className="duplicate-actions">
          <span className="duplicate-decision-note">
            Human review required before merge.
          </span>
          <button type="button" className="btn btn-xs btn-ghost" onClick={onReject} disabled={disabled}>
            {busy ? <Loader2 size={12} className="spin" aria-hidden="true" /> : <X size={12} aria-hidden="true" />}
            Not a duplicate
          </button>
          <button type="button" className="btn btn-xs btn-warning" onClick={onMerge} disabled={disabled}>
            <GitMerge size={12} aria-hidden="true" />
            {outgoing ? `Merge into ${link.other?.ref ?? "other"}` : "Accept merge"}
          </button>
        </div>
      ) : (
        <div className="duplicate-decision-note">
          {link.status === "accepted"
            ? `Merged after review${link.decided_by ? ` by ${link.decided_by}` : ""}.`
            : `Reviewed${link.decided_by ? ` by ${link.decided_by}` : ""}; records kept separate.`}
        </div>
      )}
    </article>
  );
}

function AuditTab({ detail }: { detail: IncidentDetail }) {
  return (
    <div className="drawer-tab-content">
      <div className="audit-intro">
        <span className="audit-intro-icon">
          <ShieldCheck size={18} aria-hidden="true" />
        </span>
        <div>
          <strong>Append-only operator trail</strong>
          <p>Reports, triage calculations, AI provenance, duplicate decisions and human actions are recorded in order.</p>
        </div>
      </div>
      <div className="timeline">
        {detail.audit.map((event) => {
          const meta = actionMeta(event.action);
          const Icon = eventIcon(event.action);
          return (
            <article className={`timeline-item timeline-tone-${meta.tone}`} key={event.id}>
              <span className="timeline-icon">
                <Icon size={14} aria-hidden="true" />
              </span>
              <div className="timeline-card">
                <div className="timeline-head">
                  <strong>{meta.label}</strong>
                  <span>{timeAgo(event.created_at)}</span>
                </div>
                <p>{event.message}</p>
                <div className="timeline-meta">
                  <span>
                    <UserRound size={12} aria-hidden="true" />
                    {event.actor}
                  </span>
                  <span>{event.actor_kind}</span>
                  <span>{formatDateTime(event.created_at)}</span>
                </div>
                {Object.keys(event.detail ?? {}).length ? (
                  <details className="event-detail">
                    <summary>
                      Structured detail
                      <ChevronDown size={12} aria-hidden="true" />
                    </summary>
                    <pre>{prettyJson(event.detail)}</pre>
                  </details>
                ) : null}
              </div>
            </article>
          );
        })}
      </div>
      <div className="audit-footnote">
        <Clock3 size={13} aria-hidden="true" />
        Times shown in IST. The export endpoint includes the full incident audit history.
      </div>
    </div>
  );
}

function eventIcon(action: string): typeof Activity {
  if (action.startsWith("checklist")) return ListChecks;
  if (action.startsWith("duplicate") || action.includes("merged")) return GitMerge;
  if (action.startsWith("priority")) return Scale;
  if (action.startsWith("brief")) return Sparkles;
  if (action.startsWith("incident.resolved")) return CheckCheck;
  if (action.startsWith("incident.reopened")) return RotateCcw;
  if (action.startsWith("extraction")) return Cpu;
  if (action.startsWith("alert") || action.startsWith("triage")) return Activity;
  return CheckCircle2;
}

function errorMessage(caught: unknown): string {
  if (caught instanceof ApiError) return caught.message;
  if (caught instanceof Error) return caught.message;
  return "An unexpected error occurred.";
}

function capitalize(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
