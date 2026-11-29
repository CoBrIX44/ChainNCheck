"use client"; // Error boundaries must be Client Components

import Link from "next/link";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  const message = error instanceof globalThis.Error ? error.message : "Unexpected error";
  return (
    <main className="flex flex-1 items-center justify-center px-6">
      <div role="alert" className="max-w-md rounded-md border border-border bg-surface p-6">
        <h1 className="text-lg font-semibold">Something went wrong</h1>
        <p className="mt-2 text-sm text-muted">
          The page hit an error it couldn&apos;t recover from. Your review decisions are saved on the server; nothing
          was lost.
        </p>
        <p className="mt-3 rounded bg-bg p-2 font-mono text-xs text-sev-critical">{message}</p>
        <div className="mt-4 flex gap-2">
          <Button variant="primary" onClick={() => retry()}>Try again</Button>
          <Link href="/" className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm">
            Back to projects
          </Link>
        </div>
      </div>
    </main>
  );
}
