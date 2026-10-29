import type { LucideIcon } from "lucide-react";

interface KpiCardProps {
  label: string;
  value: string | number;
  hint: string;
  icon: LucideIcon;
  tone?: "default" | "critical" | "warning" | "success" | "info";
  emphasis?: boolean;
  onClick?: () => void;
}

export function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = "default",
  emphasis = false,
  onClick,
}: KpiCardProps) {
  const content = (
    <>
      <div className="kpi-top">
        <span className="kpi-label">{label}</span>
        <span className={`kpi-icon tone-${tone}`}>
          <Icon size={16} aria-hidden="true" />
        </span>
      </div>
      <div className={`kpi-value ${emphasis ? "is-emphasized" : ""}`}>{value}</div>
      <div className="kpi-hint">{hint}</div>
    </>
  );

  if (onClick) {
    return (
      <button type="button" className={`kpi-card kpi-${tone} is-clickable`} onClick={onClick}>
        {content}
      </button>
    );
  }

  return <div className={`kpi-card kpi-${tone}`}>{content}</div>;
}
