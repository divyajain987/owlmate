"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { gradeLabel } from "@/lib/format";
import type { ChildProgress } from "@/lib/types";
import { ProgressView } from "@/components/progress-view";
import { Alert, Loading, LinkButton, PageHeader } from "@/components/ui";

export default function ChildPage() {
  const id = Number(useSearchParams().get("id"));
  const [p, setP] = useState<ChildProgress | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) { setError("No child chosen."); return; }
    api.get<ChildProgress>(`/parent/children/${id}/progress`).then(setP).catch((e) => setError(e.message));
  }, [id]);

  if (error) return <Alert tone="error">{error}</Alert>;
  if (!p) return <Loading />;
  const c = p.child;

  return (
    <>
      <PageHeader
        back={{ href: "/parent/", label: "My family" }}
        title={`${c.first_name} ${c.last_name}`}
        description={`${gradeLabel(c)} · ${c.school} · ${c.board_name} · username: ${c.username ?? "not set"}`}
        actions={
          <>
            <LinkButton href={`/parent/child/edit/?id=${id}`} variant="secondary">Edit details</LinkButton>
            <LinkButton href={`/parent/child/login/?id=${id}`} variant={c.has_password ? "secondary" : "primary"}>
              {c.has_password ? "Change username or password" : "Set up their login"}
            </LinkButton>
            <LinkButton href={`/parent/child/remove/?id=${id}`} variant="secondary" className="!text-rose-700">Remove child</LinkButton>
          </>
        }
      />
      {!c.has_password && <Alert tone="warning" className="mb-4">No login yet. Choose a username and password so they can log in.</Alert>}
      <ProgressView
        p={p}
        roundHref={(rid) => `/parent/child/round/?id=${id}&round=${rid}`}
        load={(subject) => api.get<ChildProgress>(`/parent/children/${id}/progress${subject ? `?subject=${subject}` : ""}`)}
      />
    </>
  );
}
