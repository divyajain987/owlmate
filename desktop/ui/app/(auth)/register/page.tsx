"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { formValues, useSubmit } from "@/lib/forms";
import type { Health } from "@/lib/types";
import { Alert, Button, Card, FormError, TextField } from "@/components/ui";

export default function RegisterPage() {
  const router = useRouter();
  const { busy, fields, message, submit } = useSubmit();
  const [emailReady, setEmailReady] = useState(true);

  useEffect(() => {
    api.get<Health>("/health").then((h) => setEmailReady(h.email_configured)).catch(() => undefined);
  }, []);

  return (
    <Card>
      <h1 className="text-xl font-semibold text-slate-900">Register as a parent</h1>
      <p className="mb-5 mt-1 text-sm text-slate-600">
        Once your email is confirmed you can add your children, as many as you like. They log in with a
        username and password you give them, so they don&apos;t need an email.
      </p>
      {!emailReady && (
        <Alert tone="warning" className="mb-4">
          Email isn&apos;t set up yet, so the confirmation code can&apos;t be sent. See &ldquo;Email setup&rdquo; in desktop/README.md.
        </Alert>
      )}
      <form noValidate onSubmit={(ev) => {
        const v = formValues(ev);
        submit(async () => {
          const r = await api.post<{ email: string }>("/parents", v);
          router.push(`/verify/?email=${encodeURIComponent(r.email)}`);
        });
      }}>
        <div className="grid gap-x-4 sm:grid-cols-2">
          <TextField name="first_name" label="First name" autoComplete="given-name" maxLength={50} required error={fields.first_name} autoFocus />
          <TextField name="last_name" label="Last name" autoComplete="family-name" maxLength={50} required error={fields.last_name} />
        </div>
        <TextField name="email" label="Your email" type="email" autoComplete="username" maxLength={254} required error={fields.email}
                   hint="We'll send a code to confirm it. It's your parent login name." />
        <TextField name="password" label="Choose a password" type="password" autoComplete="new-password" required error={fields.password}
                   hint="At least 8 characters." />
        <TextField name="password_confirm" label="Type the password again" type="password" autoComplete="new-password" required error={fields.password_confirm} />
        <FormError message={message} fields={fields} />
        <Button type="submit" loading={busy} className="w-full">Register</Button>
      </form>
      <p className="mt-4 text-sm text-slate-600">
        Already registered? <Link href="/login/?tab=parent" className="font-medium text-indigo-700 hover:underline">Parent login</Link>
      </p>
    </Card>
  );
}
