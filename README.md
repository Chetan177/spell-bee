# Spell Bee Voice Bot

A voice-based Spell Bee game built on [Pipecat](https://github.com/pipecat-ai/pipecat).
The bot speaks a word, the player spells it back over the mic, and the bot
evaluates the spelling — all over WebRTC, with full interruption support.

See [plan.md](plan.md) for the design overview.

## Architecture at a glance

```
Browser (Next.js + @pipecat-ai/client-js)
        │  WebRTC (SDP via /api/offer)
        ▼
FastAPI (server/app.py)
        │
        ▼
Pipecat Pipeline (server/bot.py)
  transport.in → STT (Deepgram) → SpellingCollector → GameDirector
        → [Groq LLM, optional] → TTS (Deepgram) → transport.out
```

Custom frame processors live in [server/processors/](server/processors/):

- [SpellingCollector](server/processors/spelling_collector.py) — buffers
  partial transcripts and emits one complete `SpellingAttemptFrame` per user
  turn.
- [GameDirector](server/processors/game_director.py) — owns game state,
  prompts words, validates attempts, and broadcasts state to the frontend
  via RTVI server messages.

Game logic and the hardcoded word list are in [server/game/](server/game/).

## Prerequisites

- **Python 3.10–3.12** (Pipecat doesn't yet support 3.13).
- **Node.js 18+**.
- API keys (free tiers are sufficient):
  - [Deepgram](https://console.deepgram.com/) — STT + TTS.
  - [Groq](https://console.groq.com/keys) — LLM for response flavor (optional;
    set `USE_LLM_FLAVOR=false` to skip).

## Setup

### 1. Server

```bash
cd server
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
# edit .env — paste your Deepgram and Groq keys
```

Run the server:

```bash
python app.py
# listens on http://localhost:7860
```

### 2. Frontend

```bash
cd web
npm install
cp .env.example .env.local   # default server URL is fine for local dev
npm run dev
# opens http://localhost:3000
```

## Playing

1. Open `http://localhost:3000`.
2. Click **Start Spell Bee** and allow microphone access.
3. The bot greets you and says your first word.
4. Spell it out loud, letter by letter (e.g. *"C — A — T"*).
5. The HUD updates with score and current word number after each attempt.

## Demonstrating interruptions

While the bot is mid-sentence (e.g. during the welcome or a praise line),
just start talking. Pipecat will:

1. Detect speech via Silero VAD → emit `UserStartedSpeakingFrame`.
2. Cancel the in-flight TTS (`allow_interruptions=True` on the pipeline task).
3. `GameDirector` sees the interrupt during `PROMPTING` and emits an
   acknowledgment ("Go ahead, I'm listening!") before transitioning to
   `LISTENING`.

## How turn-taking works (notes for the assignment)

- **VAD** ([SileroVADAnalyzer](https://github.com/pipecat-ai/pipecat/tree/main/src/pipecat/audio/vad))
  runs on the transport input. It emits `UserStartedSpeakingFrame` /
  `UserStoppedSpeakingFrame` based on audio energy.
- **STT** (Deepgram) streams interim and final `TranscriptionFrame`s in
  parallel.
- **SpellingCollector** uses both signals together: it accumulates final
  transcript text while the user is speaking, then on
  `UserStoppedSpeakingFrame` flushes the buffer as one `SpellingAttemptFrame`.
  This gives the downstream `GameDirector` a clean, complete utterance per
  turn — no partial reads, no double-firing.
- **GameDirector** treats `UserStartedSpeakingFrame` during `PROMPTING` as
  an interruption signal and yields the turn.
- **Pipeline-level interruption** is enabled by `allow_interruptions=True`
  on `PipelineTask`. When the user starts speaking during bot output,
  Pipecat tears down the in-flight TTS audio so the bot stops mid-word.

## Repo layout

```
spellbee/
├── plan.md
├── README.md
├── spellbe.md                  # original assignment spec
├── server/                     # Pipecat backend
│   ├── pyproject.toml
│   ├── app.py                  # FastAPI + WebRTC signaling
│   ├── bot.py                  # Pipeline definition
│   ├── game/                   # State, words, validator
│   └── processors/             # SpellingCollector, GameDirector
└── web/                        # Next.js frontend
    ├── app/
    ├── components/
    └── lib/pipecat-client.ts
```

## Configuration reference

`server/.env`:

| Var | Default | Purpose |
|---|---|---|
| `DEEPGRAM_API_KEY` | *(required)* | STT + TTS |
| `GROQ_API_KEY` | *(required if `USE_LLM_FLAVOR=true`)* | LLM rewrites |
| `USE_LLM_FLAVOR` | `true` | If false, bot uses plain hardcoded prompts |
| `WORDS_PER_SESSION` | `10` | Number of words per game |
| `LOG_LEVEL` | `INFO` | loguru level (TRACE/DEBUG/INFO/WARNING/ERROR) |
| `PORT` | `7860` | FastAPI port |

`web/.env.local`:

| Var | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_SERVER_URL` | `http://localhost:7860` | Where the browser sends the WebRTC offer |

## Known limitations

- **Letter recognition** can be flaky for confusable pairs (b/p/d, m/n).
  The validator handles phonetic letter words ("bee", "see", "dee") and
  `"double X"` patterns, but if Deepgram mishears a letter outright, you'll
  see a false negative. Watch the live transcript on the HUD to diagnose.
- **NAT traversal**: `SmallWebRTCTransport` is P2P. Works fine on localhost
  and same-LAN, but a production deployment behind NAT would need a TURN
  server.
- **Python 3.13**: Pipecat's wheel index doesn't always ship for the
  newest Python yet. Use 3.12 to avoid resolver pain.
