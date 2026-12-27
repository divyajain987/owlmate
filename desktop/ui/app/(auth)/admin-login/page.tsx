"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { formValues, useSubmit } from "@/lib/forms";
import type { Me } from "@/lib/types";
import { Button, Card, FormError, TextField } from "@/components/ui";

export default function AdminLoginPage() {
  const router = useRouter();
  const { me, loading, setMe } = useAuth();
  const { busy, fields, message, submit } = useSubmit();

  useEffect(() => {
    if (!loading && me) router.replace(homeFor(me.role));
  }, [loading, me, router]);

  return (
    <>
      <Card>
        <h1 className="text-xl font-semibold text-slate-900">Owner login</h1>
        <p className="mb-5 mt-1 text-sm text-slate-600">
          For the person who runs OwlMate on this computer: reviewing questions and adding books and papers.
        </p>
        <form noValidate onSubmit={(ev) => {
          const form = ev.currentTarget;
          const v = formValues(ev);
          submit(async () => {
            try {
              const info = await api.post<Me>("/session/admin", v);
              setMe(info);
              router.push(homeFor(info.role));
            } catch (e) {
              const pw = form.elements.namedItem("password") as HTMLInputElement | null;
              if (pw) pw.value = "";
              throw e;
            }
          });
        }}>
          <TextField name="email" label="Email" type="email" autoComplete="username" required error={fields.email} autoFocus />
          <TextField name="password" label="Password" type="password" autoComplete="current-password" required error={fields.password} />
          <FormError message={message} fields={fields} />
          <Button type="submit" loading={busy} className="w-full">Log in</Button>
        </form>
        <p className="mt-4 text-xs text-slate-500">
          There is no sign-up here. The owner account is made once at the terminal with{" "}
          <code className="rounded bg-slate-100 px-1">python -m owlmate_local create-admin</code>.
        </p>
      </Card>
      <p className="mt-4 text-center text-sm text-slate-600">
        <Link href="/login/" className="font-medium text-indigo-700 hover:underline">Back to the student and parent login</Link>
      </p>
    </>
  );
}
