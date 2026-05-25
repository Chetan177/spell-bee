"use client";

import { RTVIClient, type RTVIClientOptions, type TranscriptData } from "@pipecat-ai/client-js";
import { SmallWebRTCTransport } from "@pipecat-ai/small-webrtc-transport";

export type GameStateView = {
  phase: "idle" | "intro" | "prompting" | "listening" | "judging" | "finished";
  score: number;
  word_number: number;
  total: number;
  finished: boolean;
};

export type ClientCallbacks = {
  onGameState?: (s: GameStateView) => void;
  onTranscript?: (text: string, isFinal: boolean) => void;
  onBotSpeakingChange?: (speaking: boolean) => void;
  onUserSpeakingChange?: (speaking: boolean) => void;
  onBotAudioTrack?: (track: MediaStreamTrack) => void;
  onConnected?: () => void;
  onDisconnected?: () => void;
  onError?: (err: unknown) => void;
};

export function createSpellBeeClient(
  serverUrl: string,
  cb: ClientCallbacks = {}
): RTVIClient {
  const transport = new SmallWebRTCTransport();

  const opts: RTVIClientOptions = {
    transport,
    params: {
      baseUrl: serverUrl.replace(/\/$/, ""),
      endpoints: { connect: "/api/offer" },
    },
    enableMic: true,
    enableCam: false,
    callbacks: {
      onConnected: () => cb.onConnected?.(),
      onDisconnected: () => cb.onDisconnected?.(),
      onError: (msg) => cb.onError?.(msg),
      onBotStartedSpeaking: () => cb.onBotSpeakingChange?.(true),
      onBotStoppedSpeaking: () => cb.onBotSpeakingChange?.(false),
      onUserStartedSpeaking: () => cb.onUserSpeakingChange?.(true),
      onUserStoppedSpeaking: () => cb.onUserSpeakingChange?.(false),
      onUserTranscript: (data: TranscriptData) => {
        cb.onTranscript?.(data.text, data.final);
      },
      onTrackStarted: (track: MediaStreamTrack, participant?: { local?: boolean }) => {
        // Only attach the bot's remote audio — ignore the local mic loopback.
        if (track.kind === "audio" && !participant?.local) {
          cb.onBotAudioTrack?.(track);
        }
      },
      onServerMessage: (msg: { type?: string; state?: GameStateView }) => {
        if (msg?.type === "game_state" && msg.state) {
          cb.onGameState?.(msg.state);
        }
      },
    },
  };

  return new RTVIClient(opts);
}
