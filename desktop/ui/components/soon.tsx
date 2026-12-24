import { CalendarClock } from "lucide-react";
import { Alert, Badge, Card, PageHeader } from "./ui";

/** A screen for a feature whose backend isn't built yet: what it will do, and when it's planned. */
export function ComingSoon({
  title, summary, bullets, phase, audience,
}: { title: string; summary: string; bullets: string[]; phase: string; audience: string }) {
  return (
    <>
      <PageHeader title={title} description={summary} />
      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Badge tone="amber">Coming soon</Badge>
          <Badge tone="indigo">{phase}</Badge>
          <span className="text-xs text-slate-500">For {audience}</span>
        </div>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">What it will do</h2>
        <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-700">
          {bullets.map((b) => <li key={b}>{b}</li>)}
        </ul>
        <Alert tone="info" className="mt-5">
          <span className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4" aria-hidden />
            This page is a placeholder. It will switch on when the feature behind it is built.
          </span>
        </Alert>
      </Card>
    </>
  );
}
