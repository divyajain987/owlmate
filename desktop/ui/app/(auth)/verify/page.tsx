"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Me } from "@/lib/types";
import { CodeForm } from "@/components/codeform";

export default function VerifyPage() {
  const email = useSearchParams().get("email") ?? "";
  const router = useRouter();
  const { setMe } = useAuth();
  if (!email) { router.replace("/login/?tab=parent"); return null; }
  return (
    <>
      <CodeForm
        email={email}
        title="Check your email"
        intro={<>We sent a 6-digit code to <strong>{email}</strong>. Type it here to confirm your address. It works for 15 minutes.</>}
        button="Confirm"
        onSubmit={async (code) => {
          const info = await api.post<Me>("/verify", { email, code });
          setMe(info);
          router.push("/parent/");
        }}
        resend={async () => { await api.post("/verify/resend", { email }); }}
      />
      <p className="mt-4 text-sm text-slate-500">
        Can&apos;t find it? Look in spam, and check the address is right. If it isn&apos;t,{" "}
        <Link href="/register/" className="text-indigo-700 hover:underline">register again</Link> with the correct one.
      </p>
    </>
  );
}
