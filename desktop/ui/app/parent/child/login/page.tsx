"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { setFlash } from "@/lib/flash";
import { formValues, useSubmit } from "@/lib/forms";
import { useChild } from "@/components/use-child";
import { Alert, Button, Card, FormError, LinkButton, Loading, PageHeader, TextField } from "@/components/ui";

export default function ChildLoginPage() {
  const { id, child, error } = useChild();
  const router = useRouter();
  const { busy, fields, message, submit } = useSubmit();
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!child) return <Loading />;
  return (
    <>
      <PageHeader title={`${child.first_name}'s login`} back={{ href: `/parent/child/?id=${id}`, label: "Back" }}
                  description={`${child.first_name} will be logged out everywhere and must use the new login.`} />
      <Card className="max-w-md">
        <form noValidate onSubmit={(ev) => {
          const v = formValues(ev);
          submit(async () => {
            await api.post(`/parent/children/${id}/login`, v);
            setFlash(`${child.first_name}'s login is updated.`);
            router.push(`/parent/child/?id=${id}`);
          });
        }}>
          <TextField name="username" label="Username" defaultValue={child.username ?? ""} autoCapitalize="none" autoComplete="off" maxLength={20} required error={fields.username} autoFocus />
          <TextField name="password" label="New password" type="password" autoComplete="new-password" required error={fields.password} hint="At least 6 characters." />
          <TextField name="password_confirm" label="Type it again" type="password" autoComplete="new-password" required error={fields.password_confirm} />
          <hr className="my-5 border-slate-200" />
          <TextField name="parent_password" label="Your own password" type="password" autoComplete="current-password" required error={fields.parent_password} hint="To make sure it's you." />
          <FormError message={message} fields={fields} />
          <div className="flex gap-2">
            <Button type="submit" loading={busy}>Save login</Button>
            <LinkButton href={`/parent/child/?id=${id}`} variant="secondary">Cancel</LinkButton>
          </div>
        </form>
      </Card>
    </>
  );
}
