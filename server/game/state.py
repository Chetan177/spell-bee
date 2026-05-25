"""Game state owned by the GameDirector frame processor."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Phase(str, Enum):
    IDLE = "idle"
    INTRO = "intro"
    PROMPTING = "prompting"   # bot is saying the word
    LISTENING = "listening"   # waiting for the user to spell
    JUDGING = "judging"       # validating the attempt
    FINISHED = "finished"


@dataclass
class GameState:
    words: list[str] = field(default_factory=list)
    index: int = 0
    score: int = 0
    phase: Phase = Phase.IDLE

    @property
    def total(self) -> int:
        return len(self.words)

    @property
    def current_word(self) -> str | None:
        if 0 <= self.index < self.total:
            return self.words[self.index]
        return None

    @property
    def is_finished(self) -> bool:
        return self.index >= self.total

    def advance(self) -> None:
        self.index += 1
        if self.is_finished:
            self.phase = Phase.FINISHED

    def to_public_dict(self) -> dict:
        """State safe to send to the frontend (does NOT leak the current word)."""
        return {
            "phase": self.phase.value,
            "score": self.score,
            "word_number": self.index + 1 if not self.is_finished else self.total,
            "total": self.total,
            "finished": self.is_finished,
        }
