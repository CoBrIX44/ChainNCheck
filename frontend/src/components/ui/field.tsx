import { cn } from "@/lib/format";

const base =
  "w-full rounded-md border border-border bg-surface px-3 text-sm text-text placeholder:text-muted " +
  "focus:border-primary focus:outline-none";

export function Input({ className, ...p }: React.ComponentProps<"input">) {
  return <input {...p} className={cn(base, "h-9", className)} />;
}

export function Textarea({ className, ...p }: React.ComponentProps<"textarea">) {
  return <textarea {...p} className={cn(base, "py-2 leading-relaxed", className)} />;
}

export function Select({ className, ...p }: React.ComponentProps<"select">) {
  return <select {...p} className={cn(base, "h-9", className)} />;
}

export function Label({ children, htmlFor }: { children: React.ReactNode; htmlFor?: string }) {
  return (
    <label htmlFor={htmlFor} className="mb-1 block text-xs font-medium text-muted">
      {children}
    </label>
  );
}

export function ErrorText({ children }: { children: React.ReactNode }) {
  return children ? (
    <p role="alert" className="mt-2 text-sm text-sev-critical">
      {children}
    </p>
  ) : null;
}
