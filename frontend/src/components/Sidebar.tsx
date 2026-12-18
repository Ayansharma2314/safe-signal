import {
  Activity,
  LayoutDashboard,
  Map,
  ShieldCheck,
  Siren,
  Sparkles,
  X,
} from "lucide-react";
import type { AppConfig, ViewKey } from "../types";

interface SidebarProps {
  view: ViewKey;
  onNavigate: (view: ViewKey) => void;
  activeCount: number;
  pendingReviews: number;
  config: AppConfig | null;
  open: boolean;
  onClose: () => void;
}

const navItems: Array<{
  key: ViewKey;
  label: string;
  icon: typeof LayoutDashboard;
  group: "operations" | "assurance";
}> = [
  { key: "overview", label: "Overview", icon: LayoutDashboard, group: "operations" },
  { key: "incidents", label: "Incident queue", icon: Siren, group: "operations" },
  { key: "map", label: "Live map", icon: Map, group: "operations" },
  { key: "system", label: "System & model", icon: ShieldCheck, group: "assurance" },
];

export function Sidebar({
  view,
  onNavigate,
  activeCount,
  pendingReviews,
  config,
  open,
  onClose,
}: SidebarProps) {
  return (
    <>
      <div className={`sidebar-scrim ${open ? "is-open" : ""}`} onClick={onClose} aria-hidden="true" />
      <aside className={`sidebar ${open ? "is-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <span className="brand-wave brand-wave-one" />
            <span className="brand-wave brand-wave-two" />
            <span className="brand-core" />
          </div>
          <div className="brand-copy">
            <div className="brand-name">
              SafeSignal <span>AI</span>
            </div>
            <div className="brand-tag">Human-in-the-loop triage</div>
          </div>
          <button type="button" className="brand-close icon-btn" onClick={onClose} aria-label="Close navigation">
            <X size={17} aria-hidden="true" />
          </button>
        </div>

        <div className="city-chip">
          <span className="city-chip-icon">
            <Activity size={15} aria-hidden="true" />
          </span>
          <div>
            <strong>{config?.city.name ?? "Raipur District, Chhattisgarh"}</strong>
            <span>Pilot control room</span>
          </div>
          <span className="live-dot" title="Demo environment" />
        </div>

        <nav className="nav" aria-label="Primary navigation">
          <span className="nav-section-label">Operations</span>
          {navItems
            .filter((item) => item.group === "operations")
            .map((item) => (
              <NavButton
                key={item.key}
                item={item}
                active={view === item.key}
                badge={item.key === "incidents" ? activeCount : undefined}
                onClick={() => {
                  onNavigate(item.key);
                  onClose();
                }}
              />
            ))}

          <span className="nav-section-label">Assurance</span>
          {navItems
            .filter((item) => item.group === "assurance")
            .map((item) => (
              <NavButton
                key={item.key}
                item={item}
                active={view === item.key}
                onClick={() => {
                  onNavigate(item.key);
                  onClose();
                }}
              />
            ))}
        </nav>

        <div className="sidebar-spacer" />

        <div className="queue-review-card">
          <div className="queue-review-icon">
            <Sparkles size={16} aria-hidden="true" />
          </div>
          <div>
            <span>Duplicate reviews</span>
            <strong>{pendingReviews}</strong>
          </div>
          <button type="button" onClick={() => onNavigate("incidents")}>
            Review
          </button>
        </div>

        <div className="guardrail-card">
          <div className="guardrail-heading">
            <ShieldCheck size={16} aria-hidden="true" />
            <span>Advisory only</span>
          </div>
          <p>No autonomous dispatch, emergency call-out, or traffic control.</p>
        </div>

        <div className="sidebar-meta">
          <span>SafeSignal v{config?.app.version ?? "0.1.0"}</span>
          <span className={`env-dot env-${config?.app.environment ?? "development"}`}>
            {config?.app.environment ?? "development"}
          </span>
        </div>
      </aside>
    </>
  );
}

function NavButton({
  item,
  active,
  badge,
  onClick,
}: {
  item: (typeof navItems)[number];
  active: boolean;
  badge?: number;
  onClick: () => void;
}) {
  const Icon = item.icon;
  return (
    <button
      type="button"
      className={`nav-link ${active ? "is-active" : ""}`}
      onClick={onClick}
      aria-current={active ? "page" : undefined}
    >
      <Icon size={18} aria-hidden="true" />
      <span>{item.label}</span>
      {badge != null && badge > 0 ? <span className="nav-badge">{badge}</span> : null}
    </button>
  );
}
