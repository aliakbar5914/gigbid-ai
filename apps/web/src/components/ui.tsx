import { useEffect, useState } from "react";
import { ApiError } from "../lib/api/client";

export function Badge({ kind, children }: { kind: "ok" | "warn" | "bad" | "mute"; children: React.ReactNode }) {
  return <span className={`badge ${kind}`}>{children}</span>;
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return (
    <p className="mute" role="status" aria-live="polite">
      {what}…
    </p>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="card mute" data-testid="empty">{children}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof ApiError ? `${error.status}: ${error.message}` : String(error);
  return (
    <div className="card err" role="alert">
      Something went wrong: {msg}
    </div>
  );
}

/** Small data hook: {data, error, loading, reload}. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setLoading(true);
    fn()
      .then((d) => live && (setData(d), setError(null)))
      .catch((e) => live && setError(e))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

export function riskBadge(risk?: number | null, flags: string[] = []) {
  if (risk == null) return <Badge kind="mute">not analysed</Badge>;
  const kind = risk >= 0.65 ? "bad" : risk >= 0.33 ? "warn" : "ok";
  return (
    <Badge kind={kind}>
      risk {risk.toFixed(2)}
      {flags.length ? ` · ${flags.join(", ")}` : ""}
    </Badge>
  );
}
