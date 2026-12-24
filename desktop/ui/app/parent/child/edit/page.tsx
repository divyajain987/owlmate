"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { setFlash } from "@/lib/flash";
import { ChildForm } from "@/components/child-form";
import { useChild } from "@/components/use-child";
import { Alert, Card, Loading, PageHeader } from "@/components/ui";

export default function EditChildPage() {
  const { id, child, error } = useChild();
  const router = useRouter();
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!child) return <Loading />;
  return (
    <>
      <PageHeader title={`Edit ${child.first_name}`} back={{ href: `/parent/child/?id=${id}`, label: "Back" }} />
      <Card className="max-w-2xl">
        <ChildForm
          initial={child} submitLabel="Save changes" cancelHref={`/parent/child/?id=${id}`}
          onSubmit={async (v) => {
            await api.patch(`/parent/children/${id}`, v);
            setFlash("Saved.");
            router.push(`/parent/child/?id=${id}`);
          }}
        />
      </Card>
    </>
  );
}
