"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LogOut, Route } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useMe } from "@/lib/hooks";

/** Top bar + auth guard: unauthenticated users are sent to /login. */
export function AppShell({ crumb, actions, children }: {
  crumb?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const me = useMe();
  const router = useRouter();
  const qc = useQueryClient();
  const unauth = me.isError && (me.error as { status?: number }).status === 401;

  useEffect(() => {
    if (unauth) router.replace(`/login?next=${encodeURIComponent(window.location.pathname)}`);
  }, [unauth, router]);

  if (me.isPending || unauth) {
    return <div className="flex flex-1 items-center justify-center text-sm text-muted">Loading…</div>;
  }
  if (me.isError) {
    return (
      <div role="alert" className="flex flex-1 items-center justify-center text-sm text-sev-critical">
        Cannot reach the API ({String(me.error.message)}). Is the backend running on :8000?
      </div>
    );
  }

  async function logout() {
    await api.POST("/auth/logout");
    qc.clear();
    router.replace("/login");
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-border bg-surface px-4">
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <Route aria-hidden className="size-4 text-primary" />
          ChainNCheck
        </Link>
        {crumb && <span className="text-muted">/</span>}
        <div className="min-w-0 flex-1 truncate text-sm">{crumb}</div>
        {actions}
        <Link href="/rules" className="text-xs text-muted hover:text-text">Rules</Link>
        <span className="hidden text-xs text-muted sm:inline">
          {me.data.name} · <span className="capitalize">{me.data.role}</span>
        </span>
        <Button variant="ghost" size="sm" onClick={logout} aria-label="Sign out" title="Sign out">
          <LogOut className="size-4" />
        </Button>
      </header>
      <div className="flex min-h-0 flex-1 flex-col">{children}</div>
    </div>
  );
}
