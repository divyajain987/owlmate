"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { setFlash } from "@/lib/flash";
import { formValues, useSubmit } from "@/lib/forms";
import { useChild } from "@/components/use-child";
import { Alert, Button, Card, FormError, LinkButton, Loading, PageHeader, TextField } from "@/components/ui";

export default function RemoveChildPage() {
  const { id, child, error } = useChild();
  const router = useRouter();
  const { busy, fields, message, submit } = useSubmit();
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!child) return <Loading />;
  return (
    <>
      <PageHeader title={`Remove ${child.first_name}?`} back={{ href: `/parent/child/?id=${id}`, label: "Back" }} />
      <Card className="max-w-md">
        <Alert tone="warning" className="mb-5">
          This removes {child.first_name}&apos;s login, every round they&apos;ve played and all their answers. A full backup is saved first.
        </Alert>
        <form noValidate onSubmit={(ev) => {
          const v = formValues(ev);
          submit(async () => {
            const r = await api.post<{ backup: string }>(`/parent/children/${id}/delete`, v);
            setFlash(`${child.first_name} was removed. A backup from just before is saved as ${r.backup}; the app owner can download it.`);
            router.push("/parent/");
          });
        }}>
          <TextField name="confirm_name" label={`Type ${child.first_name}'s first name`} autoComplete="off" required error={fields.confirm_name} autoFocus />
          <TextField name="parent_password" label="Your own password" type="password" autoComplete="current-password" required error={fields.parent_password} hint="To make sure it's you." />
          <FormError message={message} fields={fields} />
          <div className="flex gap-2">
            <Button type="submit" variant="danger" loading={busy}>Remove permanently</Button>
            <LinkButton href={`/parent/child/?id=${id}`} variant="secondary">Keep them</LinkButton>
          </div>
        </form>
      </Card>
    </>
  );
}
