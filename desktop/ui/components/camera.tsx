"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Camera, X } from "lucide-react";
import { Alert, Button } from "./ui";

/**
 * Take pictures with the computer's camera (or, where the browser has no camera access, pick or take
 * photos with the phone's own camera app). The pictures are handed back as JPEG files; nothing is sent
 * anywhere until the form is submitted.
 */
export function CameraCapture({ photos, onChange }: { photos: File[]; onChange: (files: File[]) => void }) {
  const [live, setLive] = useState(false);
  const [error, setError] = useState("");
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const fallback = useRef<HTMLInputElement>(null);
  const supported = typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setLive(false);
  }, []);
  useEffect(() => stop, [stop]);

  async function start() {
    setError("");
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
      stream.current = s;
      setLive(true);
      requestAnimationFrame(() => {
        if (video.current) {
          video.current.srcObject = s;
          void video.current.play();
        }
      });
    } catch (e) {
      const name = e instanceof DOMException ? e.name : "";
      setError(
        name === "NotAllowedError" ? "The camera is blocked. Allow it in the browser's address bar, or choose a photo from a file instead."
        : name === "NotFoundError" ? "No camera was found on this computer."
        : "The camera couldn't be opened. You can choose a photo from a file instead.",
      );
    }
  }

  function snap() {
    const v = video.current;
    if (!v || !v.videoWidth) { setError("The camera isn't ready yet. Wait a moment and try again."); return; }
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")?.drawImage(v, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) { setError("That picture couldn't be saved. Try again."); return; }
      onChange([...photos, new File([blob], `capture-${Date.now()}.jpg`, { type: "image/jpeg" })]);
    }, "image/jpeg", 0.92);
  }

  const urls = useMemo(() => photos.map((f) => URL.createObjectURL(f)), [photos]);
  useEffect(() => () => urls.forEach((u) => URL.revokeObjectURL(u)), [urls]);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        {supported ? (
          live ? (
            <Button type="button" variant="secondary" onClick={stop}><X className="h-4 w-4" aria-hidden /> Close the camera</Button>
          ) : (
            <Button type="button" variant="secondary" onClick={start}><Camera className="h-4 w-4" aria-hidden /> Use the camera</Button>
          )
        ) : (
          <>
            <input
              ref={fallback} type="file" accept="image/*" capture="environment" multiple className="hidden"
              onChange={(e) => { onChange([...photos, ...Array.from(e.target.files ?? [])]); e.target.value = ""; }}
            />
            <Button type="button" variant="secondary" onClick={() => fallback.current?.click()}><Camera className="h-4 w-4" aria-hidden /> Take photos</Button>
            <span className="text-xs text-slate-500">This browser can&apos;t open the camera here, so your phone or computer&apos;s own camera is used.</span>
          </>
        )}
      </div>
      {error && <Alert tone="error" className="mt-2">{error}</Alert>}
      {live && (
        <div className="mt-3">
          <video ref={video} muted playsInline aria-label="Camera view" className="w-full max-w-md rounded-lg bg-slate-900" />
          <div className="mt-2 flex items-center gap-2">
            <Button type="button" onClick={snap}><Camera className="h-4 w-4" aria-hidden /> Take a picture</Button>
            <span className="text-xs text-slate-500">One picture per page. Keep the page flat and well lit.</span>
          </div>
        </div>
      )}
      {photos.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2" aria-label="Pictures taken">
          {photos.map((f, i) => (
            <li key={`${f.name}-${i}`} className="relative">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={urls[i]} alt={`Page ${i + 1}`} className="h-20 w-16 rounded-md border border-slate-200 object-cover" />
              <button
                type="button" aria-label={`Remove page ${i + 1}`}
                onClick={() => onChange(photos.filter((_, j) => j !== i))}
                className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-slate-800 text-white"
              ><X className="h-3 w-3" aria-hidden /></button>
              <span className="mt-0.5 block text-center text-[10px] text-slate-500">Page {i + 1}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
