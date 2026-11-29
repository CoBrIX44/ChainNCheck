"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ErrorText, Input, Label, Select } from "@/components/ui/field";
import { api, unwrap } from "@/lib/api/client";
import { qk } from "@/lib/hooks";

export function LoginForm() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const qc = useQueryClient();

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email"));
    const password = String(f.get("password"));
    setBusy(true);
    setError(null);
    try {
      const user =
        mode === "login"
          ? await unwrap(api.POST("/auth/login", { body: { email, password } }))
          : await unwrap(
              api.POST("/auth/register", {
                body: {
                  email,
                  password,
                  name: String(f.get("name")),
                  role: String(f.get("role")) as "reviewer" | "approver" | "consultant",
                },
              }),
            );
      qc.setQueryData(qk.me, user);
      const next = new URLSearchParams(window.location.search).get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
    } catch (err) {
      setError((err as Error).message || "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4" aria-label={mode === "login" ? "Sign in" : "Create account"}>
      {mode === "register" && (
        <div>
          <Label htmlFor="name">Name</Label>
          <Input id="name" name="name" required autoComplete="name" />
        </div>
      )}
      <div>
        <Label htmlFor="email">Email</Label>
        <Input id="email" name="email" type="email" required autoComplete="email" />
      </div>
      <div>
        <Label htmlFor="password">Password</Label>
        <Input
          id="password"
          name="password"
          type="password"
          required
          minLength={8}
          autoComplete={mode === "login" ? "current-password" : "new-password"}
        />
      </div>
      {mode === "register" && (
        <div>
          <Label htmlFor="role">Role</Label>
          <Select id="role" name="role" defaultValue="reviewer">
            <option value="reviewer">Reviewer (MoRTH / NHAI / NHIDCL)</option>
            <option value="approver">Approver</option>
            <option value="consultant">Consultant (self-check)</option>
          </Select>
          <p className="mt-1 text-xs text-muted">The first account on a new installation becomes the admin.</p>
        </div>
      )}
      <ErrorText>{error}</ErrorText>
      <Button variant="primary" type="submit" disabled={busy} className="w-full">
        {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
      </Button>
      <p className="text-center text-sm text-muted">
        {mode === "login" ? "No account yet? " : "Already registered? "}
        <button
          type="button"
          className="font-medium text-primary underline-offset-2 hover:underline"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "Create one" : "Sign in"}
        </button>
      </p>
    </form>
  );
}
