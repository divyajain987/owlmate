"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { homeFor, useAuth } from "@/lib/auth";
import { Loading } from "@/components/ui";

// The front door: send each person to where they belong.
export default function Home() {
  const { me, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!loading) router.replace(me ? homeFor(me.role) : "/login/");
  }, [loading, me, router]);
  return <Loading />;
}
