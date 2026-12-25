"use client";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { setFlash } from "@/lib/flash";
import { formValues, useSubmit } from "@/lib/forms";
import type { Me } from "@/lib/types";
import { Alert, Button, Card, FormError, LinkButton, Loading, PageHeader, SectionTitle, TextField } from "@/components/ui";
import { useState } from "react";
import { NotificationSettings } from "@/components/notification-settings";

export default function AccountPage() {
  const { me, setMe } = useAuth();
  const { busy, fields, message, submit } = useSubmit();
  const [saved, setSaved] = useState(false);
  if (me?.role !== "parent") return <Loading />;
  const p = me.profile;

  return (
    <>
      <PageHeader title="Your account" />

      <Card className="max-w-md">
        <h2 className="mb-4 font-semibold text-slate-900">Your name</h2>
        <form noValidate onSubmit={(ev) => {
          const v = formValues(ev);
          setSaved(false);
          submit(async () => { setMe(await api.patch<Me>("/parent/profile", v)); setSaved(true); });
        }}>
          <TextField name="first_name" label="First name" defaultValue={p.first_name} maxLength={50} required error={fields.first_name} />
          <TextField name="last_name" label="Last name" defaultValue={p.last_name} maxLength={50} required error={fields.last_name} />
          <FormError message={message} fields={fields} />
          {saved && <Alert tone="success" className="mb-4">Saved.</Alert>}
          <Button type="submit" loading={busy}>Save</Button>
        </form>
      </Card>

      <SectionTitle>Login email</SectionTitle>
      <Card className="max-w-md">
        <p className="font-medium text-slate-900">{p.email}</p>
        {p.pending_email && (
          <p className="mt-1 text-sm text-slate-600">A change to {p.pending_email} is waiting for its code.</p>
        )}
        <LinkButton href="/parent/email/" variant="secondary" className="mt-4">
          {p.pending_email ? "Finish changing email" : "Change email"}
        </LinkButton>
      </Card>

      <SectionTitle hint="Exam reminders">Reminders</SectionTitle>
      <NotificationSettings />

      <p className="mt-8 max-w-md text-sm text-slate-500">
        Backups of the whole app are made by the app owner, because a backup holds every family&apos;s accounts.
      </p>
    </>
  );
}
