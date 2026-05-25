"use client";

export type TranscriptLine = {
  text: string;
  final: boolean;
  ts: number;
};

export function Transcript({ lines }: { lines: TranscriptLine[] }) {
  if (lines.length === 0) {
    return (
      <div className="text-sm text-stone-400">
        Your spelling attempts will appear here.
      </div>
    );
  }
  return (
    <ul className="space-y-1.5 text-sm">
      {lines.slice(-8).map((l, i) => (
        <li
          key={`${l.ts}-${i}`}
          className={l.final ? "text-stone-800" : "text-stone-400 italic"}
        >
          {l.text}
        </li>
      ))}
    </ul>
  );
}
