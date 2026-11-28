import { cn } from "@/lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "accept";

const styles: Record<Variant, string> = {
  primary: "bg-primary text-white hover:brightness-110 border-transparent",
  secondary: "bg-surface text-text border-border hover:bg-bg",
  ghost: "bg-transparent text-text border-transparent hover:bg-bg",
  danger: "bg-surface text-sev-critical border-border hover:bg-sev-critical/10",
  accept: "bg-accent text-white border-transparent hover:brightness-110",
};

export function Button({
  variant = "secondary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" }) {
  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-md border font-medium transition",
        "disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-7 px-2 text-xs" : "h-9 px-3 text-sm",
        styles[variant],
        className,
      )}
    />
  );
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded border border-border bg-bg px-1 font-mono text-[10px] leading-4 text-muted">{children}</kbd>
  );
}
