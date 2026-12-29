"use client";

import Link from "next/link";
import clsx from "clsx";
import { AlertCircle, CheckCircle2, Info, Loader2, RotateCcw, TriangleAlert } from "lucide-react";
import type {
  AnchorHTMLAttributes, ComponentPropsWithRef, InputHTMLAttributes, ReactNode, SelectHTMLAttributes,
} from "react";

// ---- buttons --------------------------------------------------------------------------------

type Variant = "primary" | "secondary" | "danger" | "ghost";

const base =
  "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors " +
  "disabled:cursor-not-allowed disabled:opacity-50";
const variants: Record<Variant, string> = {
  primary: "bg-indigo-600 text-white hover:bg-indigo-700",
  secondary: "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50",
  danger: "bg-rose-600 text-white hover:bg-rose-700",
  ghost: "text-slate-700 hover:bg-slate-100",
};

export const buttonClass = (variant: Variant = "primary", extra?: string) => clsx(base, variants[variant], extra);

export function Button({
  variant = "primary", loading, className, children, disabled, ...rest
}: ComponentPropsWithRef<"button"> & { variant?: Variant; loading?: boolean }) {
  return (
    <button className={buttonClass(variant, className)} disabled={disabled || loading} {...rest}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function LinkButton({
  href, variant = "primary", className, children, ...rest
}: { href: string; variant?: Variant } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  return (
    <Link href={href} className={buttonClass(variant, className)} {...rest}>{children}</Link>
  );
}

// ---- surfaces -------------------------------------------------------------------------------

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={clsx("rounded-xl border border-slate-200 bg-white p-5 shadow-sm", className)}>{children}</div>;
}

export function PageHeader({
  title, description, back, actions,
}: { title: ReactNode; description?: ReactNode; back?: { href: string; label: string }; actions?: ReactNode }) {
  return (
    <div className="mb-6">
      {back && (
        <Link href={back.href} className="mb-2 inline-block text-sm text-slate-600 hover:text-slate-900">
          ← {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
          {description && <p className="mt-1 max-w-2xl text-sm text-slate-600">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}

export function SectionTitle({ children, hint }: { children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="mb-3 mt-8 flex items-baseline justify-between gap-3">
      <h2 className="text-lg font-semibold text-slate-900">{children}</h2>
      {hint && <p className="text-sm text-slate-500">{hint}</p>}
    </div>
  );
}

export function Stat({ value, label }: { value: ReactNode; label: string }) {
  return (
    <Card className="!p-4">
      <div className="text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      <div className="text-sm text-slate-500">{label}</div>
    </Card>
  );
}

export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "indigo" | "emerald" | "amber" | "rose" }) {
  const tones = {
    slate: "bg-slate-100 text-slate-700",
    indigo: "bg-indigo-50 text-indigo-700",
    emerald: "bg-emerald-50 text-emerald-700",
    amber: "bg-amber-50 text-amber-800",
    rose: "bg-rose-50 text-rose-700",
  };
  return <span className={clsx("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", tones[tone])}>{children}</span>;
}

export function ProgressBar({ value, label }: { value: number; label?: string }) {
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
      role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value)} aria-label={label}
    >
      <div className="h-full rounded-full bg-indigo-600 transition-all" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

// ---- messages -------------------------------------------------------------------------------

const alertStyles = {
  info: { box: "border-sky-200 bg-sky-50 text-sky-900", Icon: Info },
  success: { box: "border-emerald-200 bg-emerald-50 text-emerald-900", Icon: CheckCircle2 },
  warning: { box: "border-amber-200 bg-amber-50 text-amber-900", Icon: TriangleAlert },
  error: { box: "border-rose-200 bg-rose-50 text-rose-900", Icon: AlertCircle },
};

export function Alert({
  tone = "info", children, className,
}: { tone?: keyof typeof alertStyles; children: ReactNode; className?: string }) {
  const { box, Icon } = alertStyles[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={clsx("flex gap-3 rounded-lg border p-3 text-sm", box, className)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500" role="status">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> {label}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <Card className="text-center">
      <p className="font-medium text-slate-900">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-sm text-slate-600">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

// ---- form fields ----------------------------------------------------------------------------

interface FieldShell {
  name: string;
  label: string;
  hint?: ReactNode;
  error?: string;
  optional?: boolean;
}

function FieldWrap({ name, label, hint, error, optional, children }: FieldShell & { children: ReactNode }) {
  return (
    <div className="mb-4">
      <label htmlFor={name} className="mb-1 block text-sm font-medium text-slate-800">
        {label}{optional && <span className="font-normal text-slate-500"> (optional)</span>}
      </label>
      {children}
      {hint && !error && <p id={`${name}-hint`} className="mt-1 text-xs text-slate-500">{hint}</p>}
      {error && <p id={`${name}-error`} role="alert" className="mt-1 text-xs font-medium text-rose-600">{error}</p>}
    </div>
  );
}

const control =
  "block w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 " +
  "focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30";

export function TextField({
  name, label, hint, error, optional, className, ...rest
}: FieldShell & Omit<InputHTMLAttributes<HTMLInputElement>, "name">) {
  return (
    <FieldWrap {...{ name, label, hint, error, optional }}>
      <input
        id={name} name={name} aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${name}-error` : hint ? `${name}-hint` : undefined}
        className={clsx(control, error ? "border-rose-400" : "border-slate-300", className)}
        {...rest}
      />
    </FieldWrap>
  );
}

export function SelectField({
  name, label, hint, error, optional, options, placeholder = "Choose…", ...rest
}: FieldShell & { options: [string, string][]; placeholder?: string } & Omit<SelectHTMLAttributes<HTMLSelectElement>, "name">) {
  return (
    <FieldWrap {...{ name, label, hint, error, optional }}>
      <select
        id={name} name={name} aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${name}-error` : undefined}
        className={clsx(control, error ? "border-rose-400" : "border-slate-300")}
        {...rest}
      >
        <option value="">{placeholder}</option>
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </FieldWrap>
  );
}

export function FormError({ message, fields }: { message: string; fields: Record<string, string> }) {
  // A summary line, unless every problem is already shown next to its own field.
  if (!message) return null;
  const onlyFieldErrors = Object.keys(fields).length > 0 && message.startsWith("Please fix");
  return onlyFieldErrors ? null : <Alert tone="error" className="mb-4">{message}</Alert>;
}

/** Puts a page's choices back to how it opened. Shown wherever a page has selections to make. */
export function ResetSelections({ onReset, disabled, className }: { onReset: () => void; disabled?: boolean; className?: string }) {
  return (
    <Button type="button" variant="ghost" className={className} onClick={onReset} disabled={disabled}>
      <RotateCcw className="h-4 w-4" aria-hidden /> Reset Selections
    </Button>
  );
}

export function Tabs({ items }: { items: { href: string; label: string; active: boolean }[] }) {
  return (
    <div role="tablist" className="mb-4 inline-flex rounded-lg bg-slate-100 p-1">
      {items.map((t) => (
        <Link
          key={t.href} href={t.href} role="tab" aria-selected={t.active}
          className={clsx(
            "rounded-md px-4 py-1.5 text-sm font-medium",
            t.active ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900",
          )}
        >
          {t.label}
        </Link>
      ))}
    </div>
  );
}
