"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { formValues, useSubmit } from "@/lib/forms";
import { Button, Card, FormError, TextField } from "./ui";

/** A 6-digit code box with "send a new code". `onSubmit` does the work and throws on failure. */
export function CodeForm({
  email, title, intro, button, onSubmit, resend, extra, back = { href: "/login/?tab=parent", label: "Back to log in" },
}: {
  email: string;
  title: string;
  intro: ReactNode;
  button: string;
  onSubmit: (code: string, values: Record<string, string>) => Promise<void>;
  resend: () => Promise<void>;
  extra?: (fields: Record<string, string>) => ReactNode;
  back?: { href: string; label: string };
}) {
  const { busy, fields, message, submit } = useSubmit();
  const [notice, setNotice] = useState("");
  const [resendError, setResendError] = useState("");
  const [resending, setResending] = useState(false);

  async function sendAgain() {
    setResending(true);
    setNotice("");
    setResendError("");
    try {
      await resend();
      setNotice(`A new code is on its way to ${email}.`);
    } catch (e) {
      setResendError(e instanceof Error ? e.message : "Couldn't send a new code.");
    } finally {
      setResending(false);
    }
  }

  return (
    <Card>
      <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
      <p className="mb-5 mt-1 text-sm text-slate-600">{intro}</p>
      <form noValidate onSubmit={(ev) => { const v = formValues(ev); submit(() => onSubmit(v.code.trim(), v)); }}>
        <TextField
          name="code" label="6-digit code" error={fields.code} inputMode="numeric" autoComplete="one-time-code"
          maxLength={6} required className="max-w-[13rem] text-center text-2xl tracking-[0.4em]"
        />
        {extra?.(fields)}
        <FormError message={message} fields={fields} />
        {resendError && <p role="alert" className="mb-3 text-sm font-medium text-rose-600">{resendError}</p>}
        {notice && <p role="status" className="mb-3 text-sm text-slate-600">{notice}</p>}
        <Button type="submit" loading={busy}>{button}</Button>
      </form>
      <p className="mt-4 flex gap-3 text-sm">
        <button type="button" onClick={sendAgain} disabled={resending} className="font-medium text-indigo-700 hover:underline disabled:opacity-50">
          Send a new code
        </button>
        <span className="text-slate-300" aria-hidden>·</span>
        <Link href={back.href} className="text-slate-600 hover:text-slate-900">{back.label}</Link>
      </p>
    </Card>
  );
}
