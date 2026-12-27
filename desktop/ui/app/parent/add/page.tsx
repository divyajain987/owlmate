"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { setFlash } from "@/lib/flash";
import type { ChildSummary } from "@/lib/types";
import { ChildForm } from "@/components/child-form";
import { Card, PageHeader } from "@/components/ui";

export default function AddChildPage() {
  const router = useRouter();
  return (
    <>
      <PageHeader title="Add a child" back={{ href: "/parent/", label: "My family" }} />
      <Card className="max-w-2xl">
        <ChildForm
          submitLabel="Add child" cancelHref="/parent/"
          onSubmit={async (v) => {
            const c = await api.post<ChildSummary>("/parent/children", v);
            setFlash(`${c.first_name} is added. They can log in as "${c.username}".`);
            router.push(`/parent/child/?id=${c.id}`);
          }}
        />
      </Card>
    </>
  );
}
