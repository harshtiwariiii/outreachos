"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { EMAIL_STATUS_LABEL, ENGINE_LABEL, STAGE_LABEL, STAGES, scoreTier } from "@/lib/format";
import { IconAlert, IconCheck, IconInfo, IconPriority, IconX } from "./Icons";

/* ------------------------------------------------------------------ toasts */
const ToastContext = createContext(() => {});

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const push = useCallback((message, kind = "ok") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((t) => [...t, { id, message, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 6000 : 3200);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind === "error" ? "error" : ""}`}>
            {t.kind === "error" ? <IconAlert /> : <IconCheck />}
            <span>{t.message}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

/* ------------------------------------------------------------------ data hook */
// Loads data, keeps the previous result on screen while refetching (no layout jump).
export function useLoad(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  const reload = useCallback(async () => {
    setState((s) => ({ ...s, loading: true }));
    try {
      const data = await loaderRef.current();
      setState({ data, error: null, loading: false });
      return data;
    } catch (error) {
      setState((s) => ({ ...s, error, loading: false }));
      return null;
    }
  }, []);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, deps);
  return { ...state, reload, setData: (data) => setState((s) => ({ ...s, data })) };
}

// Wraps an async action with a busy flag and toast on error.
export function useAction() {
  const toast = useToast();
  const [busy, setBusy] = useState(null);
  const run = useCallback(
    async (key, fn, success) => {
      setBusy(key);
      try {
        const result = await fn();
        if (success) toast(typeof success === "function" ? success(result) : success);
        return result;
      } catch (e) {
        toast(e.message || "Something went wrong", "error");
        return undefined;
      } finally {
        setBusy(null);
      }
    },
    [toast]
  );
  return { busy, run };
}

/* ------------------------------------------------------------------ primitives */
export function Spinner() {
  return <span className="spinner" aria-hidden />;
}

export function Button({ busy, children, variant, size, icon: Icon, className = "", ...rest }) {
  const cls = ["btn", variant && `btn-${variant}`, size && `btn-${size}`, className].filter(Boolean).join(" ");
  return (
    <button type="button" className={cls} disabled={busy || rest.disabled} {...rest}>
      {busy ? <Spinner /> : Icon ? <Icon /> : null}
      {children}
    </button>
  );
}

export function Modal({ title, onClose, children, footer, wide }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose} aria-label="Close">
            <IconX />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function EmptyState({ icon: Icon = IconInfo, title, children, action }) {
  return (
    <div className="empty">
      <div className="icon-chip"><Icon /></div>
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

export function Banner({ kind = "warn", children }) {
  return (
    <div className={`banner ${kind === "error" ? "error" : kind === "info" ? "info" : ""}`}>
      {kind === "info" ? <IconInfo /> : <IconAlert />}
      <div>{children}</div>
    </div>
  );
}

export function ErrorBanner({ error, onRetry }) {
  if (!error) return null;
  return (
    <Banner kind="error">
      <div className="row-between wrap">
        <span>{error.message}</span>
        {onRetry && <Button size="sm" onClick={onRetry}>Retry</Button>}
      </div>
    </Banner>
  );
}

export function Skeleton({ height = 16, width = "100%", style }) {
  return <div className="skeleton" style={{ height, width, ...style }} />;
}

/* ------------------------------------------------------------------ domain badges */
export function StageBadge({ stage }) {
  if (!stage) return <span className="badge">Not scored</span>;
  const i = STAGES.indexOf(stage);
  return (
    <span className="badge">
      <span className="dot" style={{ background: `var(--stage-${i + 1})` }} />
      {STAGE_LABEL[stage] || stage}
    </span>
  );
}

export function ScoreBadge({ score, hot = 70 }) {
  if (score === null || score === undefined) return <span className="subtle">—</span>;
  return (
    <span className="score" title={`Intent score ${score}/100`}>
      <span className="score-num tabular">{score}</span>
      <span className="score-bar"><span style={{ width: `${Math.max(2, score)}%` }} /></span>
      {scoreTier(score, hot) === "hot" && <span className="hot-tag">Hot</span>}
    </span>
  );
}

export function PriorityTag({ priority }) {
  const label = { high: "High", medium: "Medium", low: "Low" }[priority] || priority;
  return (
    <span className={`priority priority-${priority}`}>
      <IconPriority />
      {label}
    </span>
  );
}

export function EngineBadge({ engine, model }) {
  const cls = engine === "llm" ? "badge-accent" : engine === "mixed" ? "badge-warn" : "";
  return (
    <span className={`badge ${cls}`} title={model ? `Model: ${model}` : "Deterministic rules"}>
      {ENGINE_LABEL[engine] || engine}
    </span>
  );
}

const EMAIL_BADGE = {
  approved: "badge-accent",
  sent: "badge-accent",
  replied: "badge-good",
  meeting_booked: "badge-good",
  bounced: "badge-crit",
};

export function EmailStatusBadge({ status }) {
  return <span className={`badge ${EMAIL_BADGE[status] || ""}`}>{EMAIL_STATUS_LABEL[status] || status}</span>;
}

export function Field({ label, children, className = "" }) {
  return (
    <label className={`field ${className}`}>
      <span className="field-label">{label}</span>
      {children}
    </label>
  );
}
