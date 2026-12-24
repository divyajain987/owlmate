"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { setFlash } from "@/lib/flash";
import { CodeForm } from "@/components/codeform";
import { TextField } from "@/components/ui";

export default function ResetPage() {
  const email = useSearchParams().get("email") ?? "";
  const router = useRouter();
  if (!email) { router.replace("/forgot/"); return null; }
  return (
    <CodeForm
      email={email}
      title="Choose a new password"
      intro={<>If <strong>{email}</strong> is registered, we&apos;ve sent it a 6-digit code. Type the code and your new password.</>}
      button="Change password"
      extra={(fields) => (
        <>
          <TextField name="password" label="New password" type="password" autoComplete="new-password" required error={fields.password} hint="At least 8 characters." />
          <TextField name="password_confirm" label="Type it again" type="password" autoComplete="new-password" required error={fields.password_confirm} />
        </>
      )}
      onSubmit={async (code, v) => {
        await api.post("/password/reset", { email, code, password: v.password, password_confirm: v.password_confirm });
        setFlash("Your password is changed. Please log in.");
        router.push("/login/?tab=parent");
      }}
      resend={async () => { await api.post("/password/forgot", { email }); }}
    />
  );
}
