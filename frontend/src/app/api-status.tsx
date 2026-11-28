"use client";

import { useEffect, useState } from "react";

type Health = { status: string; db: string };

export function ApiStatus() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setHealth)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error)
    return (
      <p className="mt-2 text-sm text-sev-critical" role="status">
        API unreachable ({error}). Start the backend on :8000.
      </p>
    );
  if (!health) return <p className="mt-2 text-sm text-muted">Checking API…</p>;
  return (
    <p className="mt-2 text-sm" role="status">
      <span className="font-medium text-accent">API {health.status}</span>
      <span className="text-muted"> · database: </span>
      <span className="font-mono">{health.db}</span>
    </p>
  );
}
