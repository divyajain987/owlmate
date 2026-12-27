"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { formValues, useSubmit } from "@/lib/forms";
import { Button, Card, FormError, LinkButton, TextField } from "@/components/ui";

export default function ForgotPage() {
  const router = useRouter();
  const { busy, fields, message, submit } = useSubmit();
  return (
    <Card>
      <h1 className="text-xl font-semibold text-slate-900">Forgot your password?</h1>
      <p className="mb-5 mt-1 text-sm text-slate-600">
        Parents: type your email and we&apos;ll send a code to choose a new password. Students: ask a parent to set a new one.
      </p>
      <form noValidate onSubmit={(ev) => {
        const v = formValues(ev);
        submit(async () => {
          await api.post("/password/forgot", { email: v.email.trim() });
          router.push(`/reset/?email=${encodeURIComponent(v.email.trim())}`);
        });
      }}>
        <TextField name="email" label="Email" type="email" autoComplete="username" required error={fields.email} autoFocus />
        <FormError message={message} fields={fields} />
        <div className="flex gap-2">
          <Button type="submit" loading={busy}>Send me a code</Button>
          <LinkButton href="/login/?tab=parent" variant="secondary">Cancel</LinkButton>
        </div>
      </form>
      <p className="mt-4 text-sm"><Link href="/login/?tab=parent" className="text-slate-600 hover:text-slate-900">Back to log in</Link></p>
    </Card>
  );
}
