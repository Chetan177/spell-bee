"""Hardcoded word list for the Spell Bee game, graded by difficulty."""

from __future__ import annotations

import random
from typing import Literal

Difficulty = Literal["easy", "medium", "hard"]

WORDS: dict[Difficulty, list[str]] = {
    "easy": [
        "cat", "dog", "book", "tree", "apple",
        "house", "water", "happy", "music", "green",
    ],
    "medium": [
        "rhythm", "island", "biscuit", "neighbor", "freight",
        "guitar", "bicycle", "honest", "vehicle", "library",
    ],
    "hard": [
        "onomatopoeia", "conscientious", "mischievous", "rendezvous",
        "bureaucracy", "entrepreneur", "questionnaire", "Mediterranean",
        "pharaoh", "silhouette",
    ],
}


def sample_words(n: int = 10, seed: int | None = None) -> list[str]:
    """Return `n` words sampled across difficulties: ~50% easy, 30% medium, 20% hard."""
    rng = random.Random(seed)
    counts = {
        "easy": max(1, round(n * 0.5)),
        "medium": max(1, round(n * 0.3)),
        "hard": max(1, n - round(n * 0.5) - round(n * 0.3)),
    }
    picked: list[str] = []
    for bucket, count in counts.items():
        picked.extend(rng.sample(WORDS[bucket], k=min(count, len(WORDS[bucket]))))
    rng.shuffle(picked)
    return picked[:n]
