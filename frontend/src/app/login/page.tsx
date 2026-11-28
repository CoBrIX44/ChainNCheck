import { Route } from "lucide-react";

import { LoginForm } from "./login-form";

export const metadata = { title: "Sign in — ChainNCheck" };

export default function LoginPage() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-16">
      <div className="w-full max-w-sm">
        <div className="mb-8">
          <p className="font-mono text-xs text-muted">km 0+000 → km 48+600</p>
          <h1 className="mt-1 flex items-center gap-2 text-2xl font-semibold tracking-tight">
            <Route aria-hidden className="size-5 text-primary" /> ChainNCheck
          </h1>
          <p className="mt-2 text-sm text-muted">
            AI-assisted review of National Highway DPRs. Every finding pinned to a chainage, a page and a code
            clause.
          </p>
        </div>
        <div className="rounded-md border border-border bg-surface p-6">
          <LoginForm />
        </div>
      </div>
    </main>
  );
}
