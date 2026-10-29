import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import type { ToastKind } from "../types";

interface ToastItem {
  id: string;
  kind: ToastKind;
  title: string;
  message?: string;
}

interface ToastApi {
  notify: (kind: ToastKind, title: string, message?: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

const toastIcons = {
  success: CheckCircle2,
  error: XCircle,
  warning: AlertTriangle,
  info: Info,
};

let toastCounter = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback((kind: ToastKind, title: string, message?: string) => {
    toastCounter += 1;
    const id = `toast-${Date.now()}-${toastCounter}`;
    setItems((current) => [...current.slice(-4), { id, kind, title, message }]);
  }, []);

  const value = useMemo(() => ({ notify }), [notify]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-stack" aria-live="polite" aria-atomic="false">
        {items.map((item) => (
          <ToastCard key={item.id} item={item} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

function ToastCard({ item, onDismiss }: { item: ToastItem; onDismiss: (id: string) => void }) {
  const Icon = toastIcons[item.kind];

  useEffect(() => {
    const timer = window.setTimeout(() => onDismiss(item.id), item.kind === "error" ? 8000 : 5000);
    return () => window.clearTimeout(timer);
  }, [item.id, item.kind, onDismiss]);

  return (
    <div className={`toast toast-${item.kind}`} role="status">
      <span className="toast-icon">
        <Icon size={18} aria-hidden="true" />
      </span>
      <div className="toast-copy">
        <strong>{item.title}</strong>
        {item.message ? <p>{item.message}</p> : null}
      </div>
      <button
        type="button"
        className="toast-close"
        aria-label="Dismiss notification"
        onClick={() => onDismiss(item.id)}
      >
        <X size={15} aria-hidden="true" />
      </button>
    </div>
  );
}

export function useToast(): ToastApi {
  const value = useContext(ToastContext);
  if (!value) throw new Error("useToast must be used inside ToastProvider");
  return value;
}
