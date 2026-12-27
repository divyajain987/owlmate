import { AppShell } from "@/components/shell";

export default function StudentLayout({ children }: { children: React.ReactNode }) {
  return <AppShell role="child">{children}</AppShell>;
}
