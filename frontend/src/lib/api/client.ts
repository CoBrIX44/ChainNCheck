import createClient from "openapi-fetch";

import type { paths } from "./schema";

/** Typed client for the FastAPI backend. Requests go to /api/* and are proxied by Next (see next.config.ts),
 * so the session cookie is first-party. */
export const api = createClient<paths>({ baseUrl: "/api", credentials: "include" });

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Throw on error responses; return data otherwise. */
export async function unwrap<T>(p: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await p;
  if (error !== undefined || !response.ok) {
    throw new ApiError(
      response.status,
      detailOf(error) || response.statusText || `Request failed (HTTP ${response.status})`,
    );
  }
  return data as T;
}

function detailOf(error: unknown): string | undefined {
  if (typeof error === "string") {
    const trimmed = error.trim();
    if (!trimmed || trimmed.startsWith("<")) return undefined;
    return trimmed.length > 240 ? `${trimmed.slice(0, 240)}…` : trimmed;
  }
  if (error && typeof error === "object" && "detail" in error) {
    const d = (error as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map((x) => (x as { msg?: string }).msg ?? String(x)).join("; ");
  }
  return undefined;
}

/** Upload with progress (fetch has no upload progress events). */
export function uploadFiles(projectId: string, files: File[], onProgress: (pct: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/projects/${projectId}/documents`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) return resolve();
      let msg = xhr.statusText;
      try {
        msg = JSON.parse(xhr.responseText).detail ?? msg;
      } catch {}
      reject(new ApiError(xhr.status, msg));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error during upload"));
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    xhr.send(fd);
  });
}
