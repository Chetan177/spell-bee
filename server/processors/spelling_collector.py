"""Custom FrameProcessor: assembles the user's full spelling attempt into one frame.

Pipecat's STT service emits a stream of `TranscriptionFrame`s (interim + final) as
the user speaks. For spell-bee scoring we want a single complete attempt per turn,
not a stream of partials. This processor buffers finals during the user's speaking
turn and emits one `SpellingAttemptFrame` per turn.

Timing detail: Deepgram pushes the *final* TranscriptionFrame ~100-500ms AFTER
the VADUserStoppedSpeakingFrame (the VAD frame triggers the finalize request).
So we cannot just flush on VAD-stop — we'd flush an empty buffer. Instead we
enter a "waiting for final" state on VAD-stop and emit the attempt when the
next final TranscriptionFrame arrives (or after a safety timeout if it never
does — e.g. silence/noise that VAD picked up but STT discarded).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from loguru import logger
from pipecat.frames.frames import (
    DataFrame,
    Frame,
    InterimTranscriptionFrame,
    InterruptionFrame,
    StartFrame,
    TranscriptionFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


@dataclass
class SpellingAttemptFrame(DataFrame):
    """A complete spelling attempt assembled from one user turn."""
    text: str = ""


# How long to wait for a final TranscriptionFrame after VAD says the user
# stopped, before giving up on this turn.
_WAIT_FOR_FINAL_TIMEOUT_S = 2.0


class SpellingCollector(FrameProcessor):
    def __init__(self) -> None:
        super().__init__()
        self._buffer: list[str] = []
        self._waiting_for_final: bool = False
        self._timeout_task: asyncio.Task | None = None

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)

        if isinstance(frame, StartFrame):
            self._reset()

        elif isinstance(frame, VADUserStartedSpeakingFrame):
            # New turn — drop any leftover state from a previous turn.
            self._reset()

        elif isinstance(frame, TranscriptionFrame):
            if frame.text:
                self._buffer.append(frame.text.strip())
            # If we're waiting for a final after VAD-stop, this is it.
            if self._waiting_for_final:
                await self._flush()

        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            # Don't flush yet — Deepgram's final transcript usually arrives
            # 100-500ms later. Mark as waiting and arm a safety timeout.
            self._waiting_for_final = True
            self._timeout_task = asyncio.create_task(self._safety_flush())

        elif isinstance(frame, InterruptionFrame):
            self._reset()

        # Default: pass through everything.
        await self.push_frame(frame, direction)

    async def _flush(self) -> None:
        text = " ".join(self._buffer).strip()
        self._reset()
        if text:
            logger.debug(f"SpellingCollector → SpellingAttemptFrame(text={text!r})")
            await self.push_frame(SpellingAttemptFrame(text=text))

    async def _safety_flush(self) -> None:
        try:
            await asyncio.sleep(_WAIT_FOR_FINAL_TIMEOUT_S)
        except asyncio.CancelledError:
            return
        if self._waiting_for_final:
            logger.debug(
                f"SpellingCollector: no final after {_WAIT_FOR_FINAL_TIMEOUT_S}s; "
                f"flushing buffer={self._buffer!r}"
            )
            await self._flush()

    def _reset(self) -> None:
        self._buffer.clear()
        self._waiting_for_final = False
        if self._timeout_task and not self._timeout_task.done():
            self._timeout_task.cancel()
        self._timeout_task = None
