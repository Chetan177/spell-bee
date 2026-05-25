"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, MicOff, Loader2 } from "lucide-react";
import type { RTVIClient } from "@pipecat-ai/client-js";

import {
  createSpellBeeClient,
  type GameStateView,
} from "@/lib/pipecat-client";
import { GameHUD } from "@/components/GameHUD";
import { Transcript, type TranscriptLine } from "@/components/Transcript";

type Status = "idle" | "connecting" | "in-call" | "finished" | "error";

const SERVER_URL =
  process.env.NEXT_PUBLIC_SERVER_URL ?? "http://localhost:7860";

export default function Page() {
  const clientRef = useRef<RTVIClient | null>(null);
  const botAudioRef = useRef<HTMLAudioElement | null>(null);

  const [status, setStatus] = useState<Status>("idle");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [gameState, setGameState] = useState<GameStateView | null>(null);
  const [botSpeaking, setBotSpeaking] = useState(false);
  const [userSpeaking, setUserSpeaking] = useState(false);
  const [transcript, setTranscript] = useState<TranscriptLine[]>([]);

  const start = useCallback(async () => {
    setStatus("connecting");
    setErrorMsg(null);
    setTranscript([]);
    setGameState(null);

    const client = createSpellBeeClient(SERVER_URL, {
      onConnected: () => setStatus("in-call"),
      onDisconnected: () => setStatus((s) => (s === "in-call" ? "finished" : s)),
      onError: (e) => {
        console.error(e);
        setErrorMsg(e instanceof Error ? e.message : String(e));
        setStatus("error");
      },
      onBotSpeakingChange: setBotSpeaking,
      onUserSpeakingChange: setUserSpeaking,
      onBotAudioTrack: (track) => {
        const el = botAudioRef.current;
        if (!el) return;
        const stream = new MediaStream([track]);
        el.srcObject = stream;
        // Autoplay must be triggered by user gesture; clicking Start counts.
        el.play().catch((err) => console.warn("audio.play() rejected:", err));
      },
      onTranscript: (text, final) => {
        setTranscript((prev) => [...prev, { text, final, ts: Date.now() }]);
      },
      onGameState: (s) => {
        setGameState(s);
        if (s.finished) setStatus("finished");
      },
    });

    clientRef.current = client;
    try {
      await client.connect();
    } catch (e) {
      console.error(e);
      setErrorMsg(e instanceof Error ? e.message : String(e));
      setStatus("error");
    }
  }, []);

  const stop = useCallback(async () => {
    const c = clientRef.current;
    clientRef.current = null;
    if (c) await c.disconnect();
  }, []);

  useEffect(() => {
    return () => {
      clientRef.current?.disconnect();
    };
  }, []);

  return (
    <main className="min-h-screen px-6 py-12 flex items-center justify-center">
      {/* Hidden audio element that plays the bot's remote audio track. */}
      <audio ref={botAudioRef} autoPlay playsInline hidden />
      <div className="w-full max-w-xl space-y-8">
        <header className="space-y-1">
          <h1 className="text-3xl font-semibold tracking-tight">Spell Bee</h1>
          <p className="text-stone-500">
            A voice-based spelling game. The bot says a word — you spell it back.
          </p>
        </header>

        {status === "idle" && (
          <div className="rounded-2xl border border-stone-200 bg-white p-6 space-y-4">
            <h2 className="text-lg font-medium">How it works</h2>
            <ol className="list-decimal list-inside text-stone-600 space-y-1 text-sm">
              <li>Click <strong>Start</strong> and allow microphone access.</li>
              <li>The bot greets you and says the first word.</li>
              <li>Spell it out loud, one letter at a time.</li>
              <li>You can interrupt the bot any time — it'll yield the turn.</li>
            </ol>
            <button
              onClick={start}
              className="inline-flex items-center gap-2 rounded-lg bg-accent px-5 py-2.5 text-white font-medium hover:bg-accent-dark transition-colors"
            >
              <Mic className="h-4 w-4" /> Start Spell Bee
            </button>
          </div>
        )}

        {status === "connecting" && (
          <div className="rounded-2xl border border-stone-200 bg-white p-6 flex items-center gap-3 text-stone-600">
            <Loader2 className="h-4 w-4 animate-spin" />
            Connecting to the bot…
          </div>
        )}

        {(status === "in-call" || status === "finished") && (
          <div className="rounded-2xl border border-stone-200 bg-white p-6 space-y-6">
            <div className="flex items-center justify-between">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
                  status === "in-call"
                    ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                    : "bg-stone-100 text-stone-600 ring-1 ring-stone-200"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    status === "in-call" ? "bg-emerald-500" : "bg-stone-400"
                  }`}
                  aria-hidden
                />
                WebRTC: {status === "in-call" ? "Connected" : "Disconnected"}
              </span>
            </div>
            <GameHUD
              state={gameState}
              botSpeaking={botSpeaking}
              userSpeaking={userSpeaking}
            />
            <div>
              <div className="text-xs uppercase tracking-wide text-stone-500 mb-2">
                You said
              </div>
              <Transcript lines={transcript} />
            </div>
            <div className="flex justify-end">
              {status === "in-call" ? (
                <button
                  onClick={stop}
                  className="inline-flex items-center gap-2 rounded-lg border border-stone-300 px-4 py-2 text-sm font-medium hover:bg-stone-100"
                >
                  <MicOff className="h-4 w-4" /> End session
                </button>
              ) : (
                <button
                  onClick={start}
                  className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-dark"
                >
                  <Mic className="h-4 w-4" /> Play again
                </button>
              )}
            </div>
          </div>
        )}

        {status === "error" && (
          <div className="rounded-2xl border border-red-300 bg-red-50 p-6 space-y-3">
            <div className="font-medium text-red-800">Something went wrong</div>
            <pre className="text-xs text-red-700 whitespace-pre-wrap">{errorMsg}</pre>
            <button
              onClick={start}
              className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm text-white hover:bg-accent-dark"
            >
              Try again
            </button>
          </div>
        )}

        <footer className="text-xs text-stone-400 text-center">
          Server: <code>{SERVER_URL}</code>
        </footer>
      </div>
    </main>
  );
}
