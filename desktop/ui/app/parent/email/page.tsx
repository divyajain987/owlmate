"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { setFlash } from "@/lib/flash";
import { formValues, useSubmit } from "@/lib/forms";
import type { Me } from "@/lib/types";
import { CodeForm } from "@/components/codeform";
import { Button, Card, FormError, LinkButton, Loading, PageHeader, TextField } from "@/components/ui";

// Change the parent's login email: new address + password, then the code sent to the new address.
// The old email keeps working until the code is typed.
export default function ChangeEmailPage() {
  const { me, setMe } = useAuth();
  const router = useRouter();
  const { busy, fields, message, submit } = useSubmit();
  if (me?.role !== "parent") return <Loading />;
  const p = me.profile;

  if (p.pending_email) {
    return (
      <div className="max-w-md">
        <PageHeader title="Change your email" back={{ href: "/parent/account/", label: "Account" }} />
        <CodeForm
          email={p.pending_email}
          title="Check your new email"
          intro={<>We sent a 6-digit code to <strong>{p.pending_email}</strong>. Type it here to finish the change. It works for 15 minutes.</>}
          button="Change my email"
          back={{ href: "/parent/account/", label: "Cancel" }}
          onSubmit={async (code) => {
            const info = await api.post<Me>("/parent/email/confirm", { code });
            setMe(info);
            if (info.role === "parent") setFlash(`Your login email is now ${info.profile.email}. Other devices have been logged out.`);
            router.push("/parent/account/");
          }}
          // Asking again needs the password again, so go back to the first step.
          resend={async () => { throw new Error("To get another code, go back and start again."); }}
        />
      </div>
    );
  }

  return (
    <>
      <PageHeader
        title="Change your email" back={{ href: "/parent/account/", label: "Account" }}
        description={`Your login email is ${p.email}. We'll send a code to the new address; the old one keeps working until you type it.`}
      />
      <Card className="max-w-md">
        <form noValidate onSubmit={(ev) => {
          const v = formValues(ev);
          submit(async () => { setMe(await api.post<Me>("/parent/email/change", v)); });
        }}>
          <TextField name="email" label="New email" type="email" autoComplete="off" maxLength={254} required error={fields.email} autoFocus />
          <TextField name="password" label="Your password" type="password" autoComplete="current-password" required error={fields.password} hint="To make sure it's you." />
          <FormError message={message} fields={fields} />
          <div className="flex gap-2">
            <Button type="submit" loading={busy}>Send me a code</Button>
            <LinkButton href="/parent/account/" variant="secondary">Cancel</LinkButton>
          </div>
        </form>
      </Card>
    </>
  );
}
