"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { formValues, useSubmit } from "@/lib/forms";
import type { Me } from "@/lib/types";
import { Button, Card, FormError, Tabs, TextField } from "@/components/ui";

export default function LoginPage() {
  const isParent = useSearchParams().get("tab") === "parent";
  const router = useRouter();
  const { me, loading, setMe } = useAuth();
  const { busy, fields, message, submit } = useSubmit();

  useEffect(() => {
    if (!loading && me) router.replace(homeFor(me.role));
  }, [loading, me, router]);

  function onSubmit(ev: React.FormEvent<HTMLFormElement>) {
    const form = ev.currentTarget;
    const values = formValues(ev);
    submit(async () => {
      try {
        const info = await api.post<Me>(isParent ? "/session/parent" : "/session/child", values);
        setMe(info);
        router.push(homeFor(info.role));
      } catch (e) {
        if (e instanceof ApiError && e.status === 403 && e.code === "unverified") {
          router.push(`/verify/?email=${encodeURIComponent(e.email ?? values.email)}`);
          return;
        }
        const pw = form.elements.namedItem("password") as HTMLInputElement | null;
        if (pw) pw.value = "";
        throw e;
      }
    });
  }

  return (
    <>
      <Tabs items={[
        { href: "/login/", label: "I'm a student", active: !isParent },
        { href: "/login/?tab=parent", label: "I'm a parent", active: isParent },
      ]} />
      <Card>
        <h1 className="mb-5 text-xl font-semibold text-slate-900">{isParent ? "Parent login" : "Student login"}</h1>
        <form key={isParent ? "parent" : "student"} noValidate onSubmit={onSubmit}>
          {isParent ? (
            <TextField name="email" label="Email" type="email" autoComplete="username" required error={fields.email} autoFocus />
          ) : (
            <TextField name="username" label="Username" autoComplete="username" autoCapitalize="none" required error={fields.username} autoFocus />
          )}
          <TextField name="password" label="Password" type="password" autoComplete="current-password" required error={fields.password} />
          <FormError message={message} fields={fields} />
          <Button type="submit" loading={busy} className="w-full">Log in</Button>
        </form>
        <p className="mt-4 text-sm text-slate-600">
          {isParent ? (
            <Link href="/forgot/" className="font-medium text-indigo-700 hover:underline">Forgot your password?</Link>
          ) : (
            "Forgot your password? Ask a parent to set a new one."
          )}
        </p>
      </Card>
      <p className="mt-4 text-center text-sm text-slate-600">
        {isParent ? "New here? " : "A parent needs to register first. "}
        <Link href="/register/" className="font-medium text-indigo-700 hover:underline">Register as a parent</Link>
      </p>
      <p className="mt-8 text-center text-xs text-slate-400">
        <Link href="/admin-login/" className="hover:text-slate-600">Owner login</Link>
      </p>
    </>
  );
}
