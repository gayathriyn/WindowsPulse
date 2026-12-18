import type { ReactNode } from "react";
import { AlertCircle, Inbox, RefreshCw, type LucideIcon } from "lucide-react";

export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function Card({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={cn("rounded-xl border border-border bg-surface shadow-panel", className)}>
      {children}
    </div>
  );
}

export function PanelHeader({
  title,
  subtitle,
  action,
  icon: Icon,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  icon?: LucideIcon;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-4 py-3 sm:px-5">
      <div className="flex items-start gap-2.5">
        {Icon ? (
          <span className="mt-0.5 rounded-md border border-border bg-raised p-1.5 text-muted">
            <Icon size={15} />
          </span>
        ) : null}
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-fg">{title}</h2>
          {subtitle ? <p className="mt-0.5 text-xs text-muted">{subtitle}</p> : null}
        </div>
      </div>
      {action ? <div className="flex items-center gap-2">{action}</div> : null}
    </div>
  );
}

type Tone = "neutral" | "info" | "success" | "warning" | "danger";

const TONES: Record<Tone, string> = {
  neutral: "border-border bg-raised text-muted",
  info: "border-sky-500/30 bg-sky-500/10 text-sky-600 dark:text-sky-400",
  success: "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  warning: "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  danger: "border-red-500/30 bg-red-500/10 text-red-600 dark:text-red-400",
};

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize tracking-wide",
        TONES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

const BUTTON_VARIANTS = {
  primary:
    "border-transparent bg-[#0b63b6] text-white hover:bg-[#095496] dark:bg-[#4aa8ff] dark:text-[#04121f] dark:hover:bg-[#78bbff]",
  secondary: "border-border bg-surface text-fg hover:bg-raised",
  ghost: "border-transparent bg-transparent text-muted hover:bg-raised hover:text-fg",
  danger: "border-red-500/40 bg-red-500/10 text-red-600 hover:bg-red-500/20 dark:text-red-400",
};

export function Button({
  variant = "secondary",
  size = "md",
  className,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof BUTTON_VARIANTS;
  size?: "sm" | "md";
}) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-lg border font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
        BUTTON_VARIANTS[variant],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4 w-full", className)} aria-hidden="true" />;
}

export function LoadingPanel({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 p-4" aria-busy="true" aria-label="Loading data">
      {Array.from({ length: rows }).map((_, index) => (
        <Skeleton key={index} className={index === 0 ? "h-6 w-1/3" : "h-9"} />
      ))}
    </div>
  );
}

export function ErrorState({
  title = "Could not load this data",
  message,
  retry,
}: {
  title?: string;
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
      <span className="rounded-full border border-red-500/30 bg-red-500/10 p-2.5 text-red-500">
        <AlertCircle size={20} />
      </span>
      <div>
        <p className="text-sm font-semibold text-fg">{title}</p>
        <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-muted">{message}</p>
      </div>
      {retry ? (
        <Button size="sm" onClick={retry}>
          <RefreshCw size={13} /> Retry
        </Button>
      ) : null}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  icon: Icon = Inbox,
  action,
}: {
  title: string;
  description: string;
  icon?: LucideIcon;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center">
      <span className="rounded-full border border-border bg-raised p-3 text-muted">
        <Icon size={20} />
      </span>
      <div>
        <p className="text-sm font-medium text-fg">{title}</p>
        <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-muted">{description}</p>
      </div>
      {action}
    </div>
  );
}

const STAT_TONES: Record<Tone, string> = {
  neutral: "text-fg",
  info: "text-sky-500",
  success: "text-emerald-500",
  warning: "text-amber-500",
  danger: "text-red-500",
};

export function StatCard({
  label,
  value,
  unit,
  hint,
  icon: Icon,
  tone = "neutral",
  children,
}: {
  label: string;
  value: string;
  unit?: string;
  hint?: string;
  icon?: LucideIcon;
  tone?: Tone;
  children?: ReactNode;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11px] font-medium uppercase tracking-wider text-muted">{label}</p>
        {Icon ? (
          <span className="rounded-md border border-border bg-raised p-1.5 text-muted">
            <Icon size={14} />
          </span>
        ) : null}
      </div>
      <p className={cn("tabular mt-2 font-mono text-2xl font-semibold tracking-tight", STAT_TONES[tone])}>
        {value}
        {unit ? <span className="ml-1 text-sm font-normal text-muted">{unit}</span> : null}
      </p>
      {hint ? <p className="mt-1 truncate text-[11px] text-muted">{hint}</p> : null}
      {children}
    </Card>
  );
}

const METER_TONES: Record<Tone, string> = {
  neutral: "bg-muted",
  info: "bg-sky-500",
  success: "bg-emerald-500",
  warning: "bg-amber-500",
  danger: "bg-red-500",
};

export function Meter({
  value,
  tone = "info",
  className,
}: {
  value: number | null;
  tone?: Tone;
  className?: string;
}) {
  const width = Math.max(0, Math.min(100, value ?? 0));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-border/70", className)}>
      <div
        className={cn("h-full rounded-full transition-[width] duration-300", METER_TONES[tone])}
        style={{ width: `${width}%` }}
      />
    </div>
  );
}

export function InfoBanner({
  tone = "info",
  children,
  className,
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  const styles: Record<Tone, string> = {
    neutral: "border-border bg-raised text-muted",
    info: "border-sky-500/25 bg-sky-500/4 text-muted",
    success: "border-emerald-500/25 bg-emerald-500/5 text-muted",
    warning: "border-amber-500/30 bg-amber-500/5 text-muted",
    danger: "border-red-500/30 bg-red-500/5 text-muted",
  };
  return (
    <div className={cn("rounded-lg border px-3.5 py-2.5 text-xs leading-relaxed", styles[tone], className)}>
      {children}
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
  htmlFor,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-xs font-medium text-fg">
        {label}
      </label>
      {children}
      {hint ? <p className="text-[11px] leading-relaxed text-muted">{hint}</p> : null}
    </div>
  );
}

export const inputClass =
  "w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg placeholder:text-muted focus:border-accent focus:outline-none";

export function PageIntro({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-fg">{title}</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">{description}</p>
      </div>
      {action}
    </div>
  );
}
