import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ChevronDown,
  Clock3,
  Menu,
  Plus,
  RefreshCw,
  ShieldCheck,
  UserRound,
  Wifi,
  WifiOff,
  Zap,
} from "lucide-react";
import type { AppConfig, ViewKey } from "../types";
import { formatClock, formatDateChip, formatTime, initials } from "../utils";

interface TopbarProps {
  view: ViewKey;
  config: AppConfig | null;
  online: boolean;
  operator: string;
  onOperatorChange: (operator: string) => void;
  onOpenAlert: () => void;
  onSimulate: () => void;
  simulating: boolean;
  refreshing: boolean;
  onRefresh: () => void;
  onToggleSidebar: () => void;
  lastUpdated: Date | null;
}

export function Topbar({
  view,
  config,
  online,
  operator,
  onOperatorChange,
  onOpenAlert,
  onSimulate,
  simulating,
  refreshing,
  onRefresh,
  onToggleSidebar,
  lastUpdated,
}: TopbarProps) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const viewLabel =
    view === "overview"
      ? "Operations overview"
      : view === "incidents"
        ? "Incident queue"
        : view === "map"
          ? "Live map"
          : "System & model";

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button type="button" className="icon-btn menu-button" onClick={onToggleSidebar} aria-label="Open navigation">
          <Menu size={20} aria-hidden="true" />
        </button>
        <div className="breadcrumb">
          <span className="breadcrumb-root">
            <Activity size={14} aria-hidden="true" />
            {config?.city.short_name ?? "Shibuya"} control room
          </span>
          <span className="breadcrumb-sep">/</span>
          <strong>{viewLabel}</strong>
        </div>
        <span className={`connection-pill ${online ? "is-online" : "is-offline"}`}>
          {online ? <Wifi size={13} aria-hidden="true" /> : <WifiOff size={13} aria-hidden="true" />}
          {online ? "API live" : "API offline"}
        </span>
      </div>

      <div className="topbar-right">
        <div className="topbar-clock" title={lastUpdated ? `Last refresh ${formatTime(lastUpdated.toISOString())}` : undefined}>
          <Clock3 size={15} aria-hidden="true" />
          <div>
            <strong>{formatClock(now)}</strong>
            <span>{formatDateChip(now)}</span>
          </div>
        </div>

        <button
          type="button"
          className={`icon-btn refresh-button ${refreshing ? "is-spinning" : ""}`}
          onClick={onRefresh}
          aria-label="Refresh data"
          title="Refresh data"
        >
          <RefreshCw size={17} aria-hidden="true" />
        </button>

        <OperatorMenu operator={operator} onChange={onOperatorChange} />

        <div className="topbar-divider" aria-hidden="true" />

        <button
          type="button"
          className="btn btn-ghost topbar-simulate"
          onClick={onSimulate}
          disabled={simulating || config?.app.demo_enabled === false}
          title="Generate two simulated operator/IoT alerts"
        >
          <Zap size={16} aria-hidden="true" />
          <span>{simulating ? "Generating…" : "Simulate feed"}</span>
        </button>

        <button type="button" className="btn btn-primary" onClick={onOpenAlert}>
          <Plus size={17} aria-hidden="true" />
          <span>New alert</span>
        </button>
      </div>
    </header>
  );
}

function OperatorMenu({ operator, onChange }: { operator: string; onChange: (value: string) => void }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(operator);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  useEffect(() => {
    setDraft(operator);
  }, [operator]);

  function save() {
    const cleaned = draft.trim().slice(0, 80);
    if (!cleaned) return;
    onChange(cleaned);
    setOpen(false);
  }

  return (
    <div className="operator-menu" ref={rootRef}>
      <button
        type="button"
        className="operator-trigger"
        onClick={() => setOpen((current) => !current)}
        aria-expanded={open}
        aria-haspopup="dialog"
        title="Set the operator name used in the audit trail"
      >
        <span className="operator-avatar">{initials(operator)}</span>
        <span className="operator-name">
          <strong>{operator}</strong>
          <small>Operator</small>
        </span>
        <ChevronDown size={14} aria-hidden="true" />
      </button>

      {open ? (
        <div className="operator-popover" role="dialog" aria-label="Operator identity">
          <div className="popover-heading">
            <span className="popover-icon">
              <UserRound size={17} aria-hidden="true" />
            </span>
            <div>
              <strong>Operator identity</strong>
              <p>Attached to every human action and audit entry.</p>
            </div>
          </div>
          <label className="field">
            <span className="field-label">Display name</span>
            <input
              className="input"
              value={draft}
              maxLength={80}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") save();
              }}
              autoFocus
            />
          </label>
          <div className="popover-note">
            <ShieldCheck size={14} aria-hidden="true" />
            No authentication in this MVP. The name is a local audit label.
          </div>
          <div className="popover-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(false)}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={save} disabled={!draft.trim()}>
              Save
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
