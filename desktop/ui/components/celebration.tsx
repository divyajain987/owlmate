"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Volume2, VolumeX } from "lucide-react";

/** What to celebrate: stars, new badges, a streak bonus. */
export interface CelebrateOpts { stars?: number; badges?: { emoji: string; name: string }[]; streakBonus?: number }

interface Ctx { celebrate: (o: CelebrateOpts) => void; muted: boolean; setMuted: (m: boolean) => void }
const CelebrationContext = createContext<Ctx>({ celebrate: () => undefined, muted: true, setMuted: () => undefined });
export const useCelebrate = () => useContext(CelebrationContext);

const SOUND_KEY = "owlmate:sound";
const SPARKS = ["✨", "⭐", "💫", "🌟", "✨"];

// ---- the sound: made here, no sound file. A rising run of bell notes and a shimmer, like magic dust. -----------------------------

let audio: AudioContext | null = null;
function audioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  if (!audio) {
    const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctor) return null;
    audio = new Ctor();
  }
  return audio;
}
/** Phones only allow sound after a tap, so the first tap anywhere wakes the sound up. */
function unlockAudio() {
  const ctx = audioContext();
  if (ctx && ctx.state === "suspended") ctx.resume().catch(() => undefined);
}

function ping(ctx: AudioContext, out: AudioNode, freq: number, at: number, length: number, gain: number, type: OscillatorType = "triangle") {
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.type = type; o.frequency.setValueAtTime(freq, at);
  g.gain.setValueAtTime(0.0001, at);
  g.gain.exponentialRampToValueAtTime(gain, at + 0.012);
  g.gain.exponentialRampToValueAtTime(0.0001, at + length);
  o.connect(g); g.connect(out);
  o.start(at); o.stop(at + length + 0.05);
}

export function playMagic() {
  const ctx = audioContext();
  if (!ctx) return;
  if (ctx.state === "suspended") ctx.resume().catch(() => undefined);
  const master = ctx.createGain();
  master.gain.value = 0.16;
  const tone = ctx.createBiquadFilter();
  tone.type = "lowpass"; tone.frequency.value = 6500;
  master.connect(tone); tone.connect(ctx.destination);
  const t = ctx.currentTime + 0.02;
  [784, 988, 1175, 1568, 1976, 2349].forEach((f, i) => ping(ctx, master, f, t + i * 0.085, 0.55, 0.9));  // the run up
  ping(ctx, master, 2637, t + 0.55, 1.3, 0.8, "sine");                                                      // the long bell
  ping(ctx, master, 2649, t + 0.55, 1.3, 0.5, "sine");
  for (let i = 0; i < 14; i++) ping(ctx, master, 2800 + Math.random() * 2600, t + 0.3 + Math.random() * 1.6, 0.18, 0.22, "sine");  // the dust
}

// ---- the picture: a badge runs across the screen, leaving sparkles, and says what was won -----------------------------------

interface Show { id: number; runner: string; caption: string }

function captionOf(o: CelebrateOpts): { runner: string; caption: string } {
  const parts: string[] = [];
  if (o.stars && o.stars > 0) parts.push(`+${o.stars} star${o.stars === 1 ? "" : "s"}!`);
  if (o.streakBonus) parts.push(`Streak bonus +${o.streakBonus}!`);
  for (const b of o.badges ?? []) parts.push(`New badge: ${b.emoji} ${b.name}`);
  return { runner: o.badges?.[0]?.emoji ?? (o.streakBonus ? "🔥" : "⭐"), caption: parts.join("  ·  ") || "Well done!" };
}

export function CelebrationProvider({ children }: { children: ReactNode }) {
  const [muted, setMutedState] = useState(true);
  const [show, setShow] = useState<Show | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const counter = useRef(0);

  useEffect(() => {
    try { setMutedState(localStorage.getItem(SOUND_KEY) === "off"); } catch { setMutedState(false); }
    const wake = () => unlockAudio();
    window.addEventListener("pointerdown", wake, { once: true });
    window.addEventListener("keydown", wake, { once: true });
    return () => { window.removeEventListener("pointerdown", wake); window.removeEventListener("keydown", wake); if (timer.current) clearTimeout(timer.current); };
  }, []);

  const setMuted = useCallback((m: boolean) => {
    setMutedState(m);
    try { localStorage.setItem(SOUND_KEY, m ? "off" : "on"); } catch { /* private mode: it just resets */ }
  }, []);

  const celebrate = useCallback((o: CelebrateOpts) => {
    if (!(o.stars && o.stars > 0) && !(o.badges && o.badges.length) && !o.streakBonus) return;
    if (timer.current) clearTimeout(timer.current);
    setShow({ id: ++counter.current, ...captionOf(o) });
    let off = false;
    try { off = localStorage.getItem(SOUND_KEY) === "off"; } catch { /* sound stays on */ }
    if (!off) { try { playMagic(); } catch { /* no sound is fine */ } }
    timer.current = setTimeout(() => setShow(null), 3800);
  }, []);

  const value = useMemo(() => ({ celebrate, muted, setMuted }), [celebrate, muted, setMuted]);
  return (
    <CelebrationContext.Provider value={value}>
      {children}
      {show && <Overlay key={show.id} show={show} />}
    </CelebrationContext.Provider>
  );
}

function Overlay({ show }: { show: Show }) {
  // the trail and the burst are made once per celebration, so they don't jump around when the page redraws
  const trail = useMemo(() => Array.from({ length: 26 }, (_, i) => ({
    left: 2 + i * 3.8, rise: 30 + Math.random() * 70, emoji: SPARKS[i % SPARKS.length], size: 0.9 + Math.random() * 0.9,
  })), []);
  const burst = useMemo(() => Array.from({ length: 18 }, (_, i) => {
    const a = (i / 18) * Math.PI * 2 + Math.random() * 0.3, d = 90 + Math.random() * 110;
    return { dx: Math.cos(a) * d, dy: Math.sin(a) * d, rot: Math.random() * 360 - 180, emoji: SPARKS[i % SPARKS.length], delay: 0.5 + Math.random() * 0.25 };
  }), []);
  return (
    <div className="pointer-events-none fixed inset-0 z-[60] overflow-hidden" aria-hidden={false}>
      <p role="status" className="sr-only">{show.caption}</p>
      <div aria-hidden className="owl-motion">
        {trail.map((s, i) => (
          <span key={i} className="owl-trail absolute text-xl" style={{ left: `${s.left}vw`, bottom: "26vh", animationDelay: `${(s.left / 100) * 2.1}s`, fontSize: `${s.size}rem`, ["--rise" as string]: `-${s.rise}px` }}>{s.emoji}</span>
        ))}
        <div className="owl-run absolute left-0" style={{ bottom: "24vh" }}>
          <span className="owl-hop block text-6xl drop-shadow-lg sm:text-7xl">{show.runner}</span>
        </div>
        <div className="absolute left-1/2 top-[38%]">
          {burst.map((s, i) => (
            <span key={i} className="owl-spark absolute text-2xl" style={{ animationDelay: `${s.delay}s`, ["--dx" as string]: `${s.dx}px`, ["--dy" as string]: `${s.dy}px`, ["--rot" as string]: `${s.rot}deg` }}>{s.emoji}</span>
          ))}
        </div>
      </div>
      <div className="absolute inset-x-0 top-[30%] flex justify-center px-4">
        <p className="owl-pop rounded-2xl bg-white/95 px-5 py-3 text-center text-xl font-bold text-indigo-700 shadow-xl ring-2 ring-amber-300 sm:text-2xl">{show.caption}</p>
      </div>
    </div>
  );
}

/** A small speaker button for the header: sound for the celebrations, on or off. */
export function SoundToggle() {
  const { muted, setMuted } = useCelebrate();
  return (
    <button type="button" onClick={() => { setMuted(!muted); if (muted) unlockAudio(); }} aria-pressed={!muted}
      aria-label={muted ? "Sound is off. Turn it on" : "Sound is on. Turn it off"} title={muted ? "Sound is off" : "Sound is on"}
      className="inline-flex h-9 w-9 items-center justify-center rounded-full text-slate-700 hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500">
      {muted ? <VolumeX className="h-5 w-5" aria-hidden /> : <Volume2 className="h-5 w-5" aria-hidden />}
    </button>
  );
}
