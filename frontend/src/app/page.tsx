import { ApiStatus } from "./api-status";

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-16">
      <p className="font-mono text-sm text-muted">km 0+000 → km 48+600</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">ChainNCheck</h1>
      <p className="mt-3 max-w-2xl text-muted">
        AI-assisted review of National Highway Detailed Project Reports. Every finding is pinned
        to a chainage, a page, and a code clause.
      </p>
      <section className="mt-10 rounded-md border border-border bg-surface p-5">
        <h2 className="text-sm font-medium text-muted">System status</h2>
        <ApiStatus />
      </section>
    </main>
  );
}
