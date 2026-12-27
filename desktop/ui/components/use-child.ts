"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import type { ChildSummary } from "@/lib/types";

/** The child named by `?id=` in the address, loaded from the parent's list (so it's always one of theirs). */
export function useChild() {
  const id = Number(useSearchParams().get("id"));
  const [child, setChild] = useState<ChildSummary | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!id) { setError("No child chosen."); return; }
    api.get<ChildSummary[]>("/parent/children")
      .then((list) => {
        const c = list.find((x) => x.id === id);
        if (c) setChild(c); else setError("That child isn't in your family.");
      })
      .catch((e) => setError(e.message));
  }, [id]);
  return { id, child, error };
}
