"use client";

import * as React from "react";

type Heard = { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> };
type Listener = { lang: string; continuous: boolean; interimResults: boolean; start(): void; stop(): void; abort(): void; onresult: ((e: Heard) => void) | null; onend: (() => void) | null; onerror: ((e: { error: string }) => void) | null };
const find = () => { const w = window as unknown as Record<string, (new () => Listener) | undefined>; return w.SpeechRecognition ?? w.webkitSpeechRecognition; };
const never = () => () => {};

/** Speaking instead of typing, using the browser's own speech recognition. Not every browser has it. */
export function useSpeech(onWords: (words: string) => void, onProblem: (reason: string) => void) {
  const able = React.useSyncExternalStore(never, () => !!find(), () => false);
  const [listening, setListening] = React.useState(false);
  const current = React.useRef<Listener | null>(null);
  React.useEffect(() => () => current.current?.abort(), []);

  const stop = () => current.current?.stop();
  const start = () => {
    const Made = find();
    if (!Made || current.current) return;
    const l = new Made();
    l.lang = navigator.language || "en-IN";
    l.continuous = true;
    l.interimResults = true;
    l.onresult = (e) => onWords(Array.from(e.results, (r) => r[0]?.transcript.trim() ?? "").join(" "));
    l.onerror = (e) => { if (e.error !== "no-speech" && e.error !== "aborted") onProblem(e.error); };
    l.onend = () => { current.current = null; setListening(false); };
    current.current = l;
    try { l.start(); setListening(true); } catch { current.current = null; onProblem("start"); }
  };
  return { able, listening, start, stop };
}
