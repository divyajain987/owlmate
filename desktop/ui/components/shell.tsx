"use client";

import { Suspense, useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import clsx from "clsx";
import { LogOut } from "lucide-react";
import { useAuth, useRequireRole } from "@/lib/auth";
import { takeFlash } from "@/lib/flash";
import { gradeLabel } from "@/lib/format";
import { Alert, Loading } from "./ui";
import { AlertsBell } from "./alerts";

interface NavItem { href: string; label: string; soon?: boolean }

// Four tabs for a child, each a thing they can do today. (Feedback and the privacy page are links at the foot; the
// "Written answers" and "Ask Maa" screens are hidden until they exist.)
const STUDENT_NAV: NavItem[] = [
  { href: "/practice/", label: "Practice" },
  { href: "/study-plan/", label: "My tests" },
  { href: "/progress/", label: "Progress" },
  { href: "/rewards/", label: "Stars" },
];

const ADMIN_NAV: NavItem[] = [
  { href: "/admin/", label: "Overview" },
  { href: "/admin/review/", label: "Review questions" },
  { href: "/admin/reports/", label: "Student reports" },
  { href: "/admin/feedback/", label: "Feedback" },
  { href: "/admin/library/", label: "Content library" },
  { href: "/admin/knowledge/", label: "Knowledge base" },
  { href: "/admin/sharing/", label: "Library access" },
];

// Four tabs for a parent. Rewards and treats are one press away on My family; feedback is a link at the foot.
const PARENT_NAV: NavItem[] = [
  { href: "/parent/", label: "My family" },
  { href: "/parent/study-plans/", label: "Tests and calendar" },
  { href: "/parent/content-library/", label: "Content library" },
  { href: "/parent/account/", label: "Account" },
];

function Brand() {
  return (
    <span className="flex items-center gap-2 text-base font-semibold tracking-tight text-slate-900">
      <span aria-hidden className="text-xl">🦉</span> OwlMate
    </span>
  );
}

/** A one-time message (like "Saved.") left by the page before this one. */
export function FlashBanner() {
  const [message, setMessage] = useState<string | null>(null);
  const pathname = usePathname();
  useEffect(() => { setMessage(takeFlash()); }, [pathname]);
  if (!message) return null;
  return <Alert tone="success" className="mb-4">{message}</Alert>;
}

export function AppShell({ role, children }: { role: "parent" | "child" | "admin"; children: ReactNode }) {
  const me = useRequireRole(role);
  const { logout } = useAuth();
  const pathname = usePathname();
  if (!me) return <Loading />;

  const nav = role === "parent" ? PARENT_NAV : role === "admin" ? ADMIN_NAV : STUDENT_NAV;
  const isActive = (href: string) =>
    href === "/admin/" ? pathname === "/admin/"
      : href === "/parent/" ? pathname === "/parent/" || pathname.startsWith("/parent/child") || pathname === "/parent/add/" || pathname.startsWith("/parent/rewards") || pathname.startsWith("/parent/feedback")
      : href === "/practice/" ? pathname.startsWith("/practice/") || pathname.startsWith("/results/")
      : pathname.startsWith(href);

  const who =
    me.role === "admin"
      ? { badge: "Owner", name: me.profile.name }
      : me.role === "parent"
        ? { badge: "Parent", name: me.profile.first_name }
        : { badge: gradeLabel(me.profile), name: me.profile.first_name };

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3">
          <Link href={role === "parent" ? "/parent/" : role === "admin" ? "/admin/" : "/practice/"} aria-label="OwlMate home"><Brand /></Link>
          <div className="flex items-center gap-3 text-sm">
            <span className="hidden items-center gap-2 sm:flex">
              <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">{who.badge}</span>
              <span className="font-medium text-slate-800">{who.name}</span>
            </span>
            <AlertsBell role={role} />
            <button
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-medium text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-4 w-4" aria-hidden /> Log out
            </button>
          </div>
        </div>
        <nav aria-label="Main" className="mx-auto max-w-5xl overflow-x-auto px-4">
          <ul className="flex gap-1">
            {nav.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={isActive(item.href) ? "page" : undefined}
                  className={clsx(
                    "flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium",
                    isActive(item.href)
                      ? "border-indigo-600 text-indigo-700"
                      : "border-transparent text-slate-600 hover:text-slate-900",
                  )}
                >
                  {item.label}
                  {item.soon && <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500">Soon</span>}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8">
        <Suspense fallback={<Loading />}>
          <FlashBanner />
          {children}
        </Suspense>
      </main>
      <footer className="mx-auto max-w-5xl px-4 pb-8 text-xs text-slate-500">
        <Link href="/privacy/" className="underline hover:text-slate-800">Privacy and terms</Link>
        {role !== "admin" && <> · <Link href={role === "parent" ? "/parent/feedback/" : "/feedback/"} className="underline hover:text-slate-800">Send feedback</Link></>}
      </footer>
    </div>
  );
}

/** The centred layout for log in, register and the code screens. */
export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center px-4 py-10">
      <Link href="/login/" className="mb-8" aria-label="OwlMate"><Brand /></Link>
      <div className="w-full max-w-md">
        <Suspense fallback={<Loading />}>
          <FlashBanner />
          {children}
        </Suspense>
      </div>
      <p className="mt-8 text-xs text-slate-500"><Link href="/privacy/" className="underline hover:text-slate-800">Privacy and terms</Link></p>
    </div>
  );
}
