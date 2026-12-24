"use client";

import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { api } from "@/lib/api";
import type { BackupFile } from "@/lib/types";
import { Alert, Button, Card } from "./ui";

export function Backups() {
  const [files, setFiles] = useState<BackupFile[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => { api.get<BackupFile[]>("/parent/backups").then(setFiles).catch((e) => setError(e.message)); }, []);

  async function backUp() {
    setBusy(true);
    setError("");
    try {
      const b = await api.post<BackupFile>("/parent/backups");
      setFiles(await api.get<BackupFile[]>("/parent/backups"));
      window.location.href = `/api/parent/backups/${encodeURIComponent(b.name)}`;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't make a backup.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <p className="text-sm text-slate-600">
        Everyone&apos;s progress and logins are in one file on this Mac. Make a backup now and then, and copy it somewhere safe
        (iCloud Drive, a USB stick). Backups contain every account, so keep them private.
      </p>
      <Button onClick={backUp} loading={busy} className="mt-4">Back up now</Button>
      {error && <Alert tone="error" className="mt-4">{error}</Alert>}
      <h3 className="mb-2 mt-5 text-sm font-semibold text-slate-900">Recent backups</h3>
      {files === null ? null : files.length === 0 ? (
        <p className="text-sm text-slate-500">No backups yet.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {files.slice(0, 5).map((f) => (
            <li key={f.name}>
              <a className="inline-flex items-center gap-1.5 text-indigo-700 hover:underline" href={`/api/parent/backups/${encodeURIComponent(f.name)}`}>
                <Download className="h-3.5 w-3.5" aria-hidden /> {f.name}
              </a>
              <span className="text-slate-500"> ({Math.max(1, Math.round(f.bytes / 1024))} KB)</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
