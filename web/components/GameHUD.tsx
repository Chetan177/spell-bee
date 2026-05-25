"use client";

import { GameStateView } from "@/lib/pipecat-client";

const PHASE_LABEL: Record<GameStateView["phase"], string> = {
  idle: "Idle",
  intro: "Get ready…",
  prompting: "Listen carefully",
  listening: "Your turn — spell it!",
  judging: "Checking…",
  finished: "Finished",
};

export function GameHUD({
  state,
  botSpeaking,
  userSpeaking,
}: {
  state: GameStateView | null;
  botSpeaking: boolean;
  userSpeaking: boolean;
}) {
  if (!state) {
    return (
      <div className="text-stone-500 text-sm">Waiting for the bot to greet you…</div>
    );
  }

  const phaseLabel = PHASE_LABEL[state.phase] ?? state.phase;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <span
          className={`inline-block h-3 w-3 rounded-full ${
            userSpeaking
              ? "bg-emerald-500 animate-pulse"
              : botSpeaking
              ? "bg-accent animate-pulse"
              : "bg-stone-300"
          }`}
          aria-hidden
        />
        <span className="text-lg font-medium">{phaseLabel}</span>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <Stat label="Score" value={`${state.score} / ${state.total}`} />
        <Stat
          label="Word"
          value={state.finished ? "—" : `${state.word_number} of ${state.total}`}
        />
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-stone-200 bg-white p-4">
      <div className="text-xs uppercase tracking-wide text-stone-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums">{value}</div>
    </div>
  );
}
