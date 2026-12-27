"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Progress } from "@/lib/types";
import { ProgressView } from "@/components/progress-view";
import { Alert, Loading, PageHeader } from "@/components/ui";

export default function ProgressPage() {
  const [p, setP] = useState<Progress | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api.get<Progress>("/progress").then(setP).catch((e) => setError(e.message)); }, []);
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!p) return <Loading />;
  return (
    <>
      <PageHeader title="My progress" description="How practice is going: overall, subject by subject, and topic by topic." />
      <ProgressView
        p={p}
        roundHref={(id) => `/results/?round=${id}`}
        load={(subject) => api.get<Progress>(`/progress${subject ? `?subject=${subject}` : ""}`)}
      />
    </>
  );
}
