import { useState, type FormEvent, type ReactNode } from "react";
import { GitMerge, Loader2, RotateCcw, Scale, ShieldAlert } from "lucide-react";
import type { DuplicateLink, PriorityBand, ResolutionCode } from "../types";
import { Dialog } from "./Dialog";

const fieldBusy = (busy: boolean) => (busy ? "Saving…" : null);

interface ResolveDialogProps {
  refCode: string;
  codes: ResolutionCode[];
  busy: boolean;
  onClose: () => void;
  onSubmit: (code: string, note: string) => void;
}

export function ResolveDialog({ refCode, codes, busy, onClose, onSubmit }: ResolveDialogProps) {
  const fallbackCodes: ResolutionCode[] = [
    { code: "resolved_on_scene", label: "Resolved on scene" },
    { code: "false_alarm", label: "False alarm" },
    { code: "referred", label: "Referred to responsible team" },
    { code: "duplicate", label: "Duplicate of another incident" },
    { code: "other", label: "Other" },
  ];
  const available = codes.length ? codes : fallbackCodes;
  const [code, setCode] = useState(available[0]?.code ?? "resolved_on_scene");
  const [note, setNote] = useState("");
  const canSubmit = note.trim().length >= 4 && !busy;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (canSubmit) onSubmit(code, note.trim());
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title="Resolve incident"
      eyebrow={`${refCode} · human decision`}
      subtitle="Close the incident with a reason that will remain in the audit trail."
      icon={<ShieldAlert size={20} />}
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" form="resolve-form" className="btn btn-success" disabled={!canSubmit}>
            {busy ? <Loader2 size={15} className="spin" aria-hidden="true" /> : null}
            {fieldBusy(busy) ?? "Resolve incident"}
          </button>
        </>
      }
    >
      <form id="resolve-form" className="form-stack" onSubmit={submit}>
        <label className="field">
          <span className="field-label">Resolution</span>
          <select className="input select" value={code} onChange={(event) => setCode(event.target.value)}>
            {available.map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field-label">Resolution note <em>required</em></span>
          <textarea
            className="input textarea"
            rows={4}
            maxLength={1000}
            placeholder="What did the operator confirm? Include evidence for closure."
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <span className="field-hint">Minimum 4 characters. Stored verbatim in the audit log.</span>
        </label>
        <div className="inline-notice">
          <ShieldAlert size={15} aria-hidden="true" />
          The system does not dispatch services or change traffic infrastructure when resolving an incident.
        </div>
      </form>
    </Dialog>
  );
}

interface ReopenDialogProps {
  refCode: string;
  busy: boolean;
  onClose: () => void;
  onSubmit: (note: string) => void;
}

export function ReopenDialog({ refCode, busy, onClose, onSubmit }: ReopenDialogProps) {
  const [note, setNote] = useState("");
  const canSubmit = note.trim().length >= 4 && !busy;

  return (
    <Dialog
      open
      onClose={onClose}
      title="Reopen incident"
      eyebrow={`${refCode} · human decision`}
      subtitle="Return the incident to active response with a documented reason."
      icon={<RotateCcw size={20} />}
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!canSubmit}
            onClick={() => canSubmit && onSubmit(note.trim())}
          >
            {busy ? <Loader2 size={15} className="spin" aria-hidden="true" /> : null}
            {busy ? "Reopening…" : "Reopen incident"}
          </button>
        </>
      }
    >
      <label className="field">
        <span className="field-label">Reason for reopening <em>required</em></span>
        <textarea
          className="input textarea"
          rows={4}
          maxLength={500}
          placeholder="New information, recurring hazard, or closure that did not hold."
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        <span className="field-hint">The previous resolution is retained in the audit detail.</span>
      </label>
    </Dialog>
  );
}

interface OverrideDialogProps {
  refCode: string;
  computedBand: PriorityBand;
  currentOverride: PriorityBand | null;
  busy: boolean;
  onClose: () => void;
  onSubmit: (band: PriorityBand, reason: string) => void;
}

export function OverrideDialog({
  refCode,
  computedBand,
  currentOverride,
  busy,
  onClose,
  onSubmit,
}: OverrideDialogProps) {
  const [band, setBand] = useState<PriorityBand>(currentOverride ?? computedBand);
  const [reason, setReason] = useState("");
  const canSubmit = reason.trim().length >= 8 && !busy;

  return (
    <Dialog
      open
      onClose={onClose}
      title="Override priority"
      eyebrow={`${refCode} · audited decision`}
      subtitle="The deterministic score is retained. Only the effective band changes."
      icon={<Scale size={20} />}
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-warning"
            disabled={!canSubmit}
            onClick={() => canSubmit && onSubmit(band, reason.trim())}
          >
            {busy ? <Loader2 size={15} className="spin" aria-hidden="true" /> : null}
            {busy ? "Saving…" : "Apply override"}
          </button>
        </>
      }
    >
      <div className="form-stack">
        <div className="computed-band-row">
          <div>
            <span className="field-label">Computed band</span>
            <strong>{computedBand}</strong>
          </div>
          <p>The scoring engine never sees this override. The original calculation remains auditable.</p>
        </div>
        <label className="field">
          <span className="field-label">Effective band</span>
          <div className="band-choice-grid">
            {(["P1", "P2", "P3", "P4"] as PriorityBand[]).map((item) => (
              <button
                type="button"
                key={item}
                className={`band-choice band-choice-${item.toLowerCase()} ${band === item ? "is-selected" : ""}`}
                onClick={() => setBand(item)}
              >
                <span>{item}</span>
                <small>{item === "P1" ? "Critical" : item === "P2" ? "High" : item === "P3" ? "Moderate" : "Low"}</small>
              </button>
            ))}
          </div>
        </label>
        <label className="field">
          <span className="field-label">Reason <em>required</em></span>
          <textarea
            className="input textarea"
            rows={4}
            maxLength={500}
            placeholder="Explain the operational context not captured by the deterministic score."
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <span className="field-hint">Minimum 8 characters. Recorded with the operator name and timestamp.</span>
        </label>
      </div>
    </Dialog>
  );
}

interface MergeDialogProps {
  link: DuplicateLink;
  incidentRef: string;
  busy: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

export function MergeDialog({ link, incidentRef, busy, onClose, onConfirm }: MergeDialogProps) {
  const other = link.other;
  const message: ReactNode = link.direction === "outgoing" ? (
    <>
      <strong>{incidentRef}</strong> will become a merged duplicate of <strong>{other?.ref ?? "the other incident"}</strong>.
      Reports and safety signals move to the surviving record; the source record is retained for audit.
    </>
  ) : (
    <>
      <strong>{other?.ref ?? "The other incident"}</strong> will become a merged duplicate of <strong>{incidentRef}</strong>.
      Reports and safety signals move into this record; the source record is retained for audit.
    </>
  );

  return (
    <Dialog
      open
      onClose={onClose}
      title="Confirm duplicate merge"
      eyebrow={`${link.score_percent}% duplicate match`}
      subtitle="This changes the incident record but does not dispatch any service."
      icon={<GitMerge size={20} />}
      size="sm"
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="button" className="btn btn-warning" onClick={onConfirm} disabled={busy}>
            {busy ? <Loader2 size={15} className="spin" aria-hidden="true" /> : null}
            {busy ? "Merging…" : "Accept & merge"}
          </button>
        </>
      }
    >
      <div className="merge-confirm">
        <p>{message}</p>
        {other ? (
          <div className="merge-other">
            <span className="mono-ref">{other.ref}</span>
            <span>{other.title}</span>
            <span>{other.location_label}</span>
          </div>
        ) : null}
        <ul className="merge-reasons">
          {link.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
        <p className="merge-audit-note">
          Both records keep an audit event. A wrong merge can be investigated but cannot be silently undone.
        </p>
      </div>
    </Dialog>
  );
}
