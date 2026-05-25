"""Custom FrameProcessor that drives the Spell Bee game flow.

GameDirector owns the GameState. It reacts to:
  - StartFrame              → pick words, greet, ask first word
  - SpellingAttemptFrame    → validate, give feedback, advance to next word
  - UserStartedSpeakingFrame during bot speech → already cancelled upstream by
                              Pipecat's interruption handling; we just log it
                              so we know to expect the next user turn.

It emits user-facing speech via TTSSpeakFrame (plain strings) so the pipeline
works without an LLM. When `use_llm_flavor=True`, it instead emits
LLMMessagesFrame with a system+user prompt, and the downstream LLM service
rewrites the line into something more excited and varied before TTS.

State updates are broadcast to the frontend via RTVIServerMessageFrame.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from loguru import logger
from pipecat.frames.frames import (
    DataFrame,
    EndFrame,
    Frame,
    LLMContextFrame,
    TTSSpeakFrame,
    VADUserStartedSpeakingFrame,
)
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.processors.frameworks.rtvi import RTVIServerMessageFrame

from game.state import GameState, Phase
from game.validator import check_spelling, normalize_spelling
from game.words import sample_words
from processors.spelling_collector import SpellingAttemptFrame


@dataclass
class BeginGameFrame(DataFrame):
    """Injected from outside the pipeline (on_client_connected) to start the game.

    We don't greet on StartFrame because that fires before the WebRTC media path
    is fully established — early TTS audio would be dropped.
    """
    pass


class GameDirector(FrameProcessor):
    def __init__(
        self,
        words_per_session: int = 10,
        use_llm_flavor: bool = False,
        seed: int | None = None,
    ) -> None:
        super().__init__()
        self._words_per_session = words_per_session
        self._use_llm_flavor = use_llm_flavor
        self._seed = seed
        self._state = GameState()

    # ---- Frame handling -------------------------------------------------

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)

        if isinstance(frame, BeginGameFrame):
            await self._begin_session()
            return

        if isinstance(frame, SpellingAttemptFrame):
            await self._handle_attempt(frame.text)
            return

        if isinstance(frame, VADUserStartedSpeakingFrame) and self._state.phase == Phase.PROMPTING:
            logger.info("User interrupted bot mid-prompt; yielding the turn.")
            await self._set_phase(Phase.LISTENING)

        await self.push_frame(frame, direction)

    # ---- Game flow ------------------------------------------------------

    async def _begin_session(self) -> None:
        self._state = GameState(
            words=sample_words(self._words_per_session, seed=self._seed),
            phase=Phase.INTRO,
        )
        logger.info(f"Starting session with words: {self._state.words}")
        await self._broadcast_state()

        await self._say(
            f"Welcome to the Spell Bee! I'll say {self._state.total} words, "
            "and you spell each one back to me. Ready? Here's your first word.",
            intent="introduce_game",
        )
        await self._prompt_current_word()

    async def _prompt_current_word(self) -> None:
        word = self._state.current_word
        if word is None:
            await self._finish_session()
            return

        await self._set_phase(Phase.PROMPTING)
        # Two repetitions help the user catch the word; the second pause also
        # gives Deepgram VAD a clear end-of-bot-turn signal.
        await self._say(
            f"Your word is: {word}. Again, {word}. Please spell it.",
            intent="prompt_word",
            literal=True,   # never let the LLM rewrite the actual word
        )
        await self._set_phase(Phase.LISTENING)

    async def _handle_attempt(self, raw_text: str) -> None:
        if self._state.phase != Phase.LISTENING:
            logger.debug(f"Ignoring attempt outside LISTENING phase: {raw_text!r}")
            return

        target = self._state.current_word
        if target is None:
            return

        await self._set_phase(Phase.JUDGING)
        normalized = normalize_spelling(raw_text)
        correct = check_spelling(raw_text, target)
        logger.info(
            f"Attempt for {target!r}: raw={raw_text!r} normalized={normalized!r} → {correct}"
        )

        if correct:
            self._state.score += 1
            await self._say(
                random.choice([
                    f"Correct! Great job spelling {target}.",
                    f"That's right! {target} — nicely done.",
                    f"Yes! You nailed {target}.",
                ]),
                intent="praise",
            )
        else:
            await self._say(
                f"Not quite. The correct spelling of {target} is "
                + ", ".join(list(target.upper()))
                + f". {target}.",
                intent="correction",
                literal=True,
            )

        self._state.advance()
        await self._broadcast_state()

        if self._state.is_finished:
            await self._finish_session()
        else:
            await self._prompt_current_word()

    async def _finish_session(self) -> None:
        await self._set_phase(Phase.FINISHED)
        await self._say(
            f"That's the end of the Spell Bee! Your final score is "
            f"{self._state.score} out of {self._state.total}. Thanks for playing!",
            intent="finish",
        )
        await self.push_frame(EndFrame())

    # ---- Output helpers -------------------------------------------------

    async def _say(self, text: str, *, intent: str, literal: bool = False) -> None:
        """Speak a line. If LLM flavor is on (and not literal), route through the LLM
        for variety; otherwise emit a plain TTSSpeakFrame."""
        if self._use_llm_flavor and not literal:
            context = LLMContext(messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an excited, encouraging Spell Bee host for kids. "
                        "Rewrite the user's line in ONE short sentence (max 15 words), "
                        "keeping it warm, upbeat, and natural for speech. "
                        "Do NOT add new information, do NOT mention spelling letters, "
                        "do NOT add quotes. Reply with only the rewritten sentence."
                    ),
                },
                {"role": "user", "content": text},
            ])
            await self.push_frame(LLMContextFrame(context=context))
        else:
            await self.push_frame(TTSSpeakFrame(text=text))

    async def _set_phase(self, phase: Phase) -> None:
        if self._state.phase == phase:
            return
        self._state.phase = phase
        await self._broadcast_state()

    async def _broadcast_state(self) -> None:
        await self.push_frame(
            RTVIServerMessageFrame(
                data={"type": "game_state", "state": self._state.to_public_dict()}
            )
        )
