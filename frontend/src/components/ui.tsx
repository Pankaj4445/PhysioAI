import { useState, type FormEvent, type ReactNode } from "react";
import { Activity, ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import type { Citation } from "../types";

export function Brand({ to = "/" }: { to?: string }) {
  return (
    <Link className="brand" to={to}>
      <span className="brand-mark">
        <Activity size={21} />
      </span>
      <span>
        Physio<span>AI</span>
      </span>
    </Link>
  );
}

export function PageTitle({
  title,
  detail,
  action,
}: {
  title: string;
  detail?: string;
  action?: ReactNode;
}) {
  return (
    <header className="page-title">
      <div>
        <h1>{title}</h1>
        {detail && <p>{detail}</p>}
      </div>
      {action}
    </header>
  );
}
export function Card({
  title,
  children,
  className = "",
}: {
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {title && <h2>{title}</h2>}
      {children}
    </section>
  );
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
export function State({
  loading,
  error,
  empty,
}: {
  loading?: boolean;
  error?: unknown;
  empty?: string;
}) {
  if (loading)
    return <div className="skeleton" role="status" aria-label="Loading" />;
  if (error)
    return (
      <div className="notice error" role="alert">
        {error instanceof Error ? error.message : "Something went wrong."}
      </div>
    );
  return empty ? <p className="empty">{empty}</p> : null;
}
export function Status({ value }: { value: string }) {
  return (
    <span className={`status status-${value.toLowerCase()}`}>
      {value.toLowerCase().replaceAll("_", " ")}
    </span>
  );
}
export function Sources({ citations }: { citations: Citation[] }) {
  return (
    citations.length > 0 && (
      <details className="sources">
        <summary>Sources ({citations.length})</summary>
        <ol>
          {citations.map((source) => (
            <li key={source.number}>
              {source.source?.match(/^https?:\/\//) ? (
                <a href={source.source} target="_blank" rel="noreferrer">
                  {source.title} <ArrowUpRight size={13} />
                </a>
              ) : (
                source.title
              )}
              {source.author_doctor_id && (
                <small>Doctor-contributed protocol</small>
              )}
            </li>
          ))}
        </ol>
      </details>
    )
  );
}
export function useAction<T>() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [success, setSuccess] = useState("");
  async function run(action: () => Promise<T>, message = "") {
    setBusy(true);
    setError(undefined);
    setSuccess("");
    try {
      const result = await action();
      setSuccess(message);
      return result;
    } catch (problem) {
      setError(problem);
      return undefined;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, success, run };
}
export function Feedback({
  error,
  success,
}: {
  error?: unknown;
  success?: string;
}) {
  return (
    <>
      <State error={error} />
      {success && (
        <p className="notice success" role="status">
          {success}
        </p>
      )}
    </>
  );
}
export function form(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return new FormData(event.currentTarget);
}
export function text(data: FormData, key: string) {
  return String(data.get(key) ?? "");
}
export function dateLabel(value: string) {
  return new Date(value).toLocaleString([], {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  });
}
export function today() {
  return new Date().toISOString().slice(0, 10);
}
