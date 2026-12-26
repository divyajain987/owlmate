import { AppShell } from "@/components/shell";

export default function ParentLayout({ children }: { children: React.ReactNode }) {
  return <AppShell role="parent">{children}</AppShell>;
}
