"""Normalize a spoken spelling attempt and compare it to a target word."""

from __future__ import annotations

import re

# Letter-word -> letter map. Deepgram usually returns single characters, but
# falls back to phonetic spellings when confidence is low.
LETTER_WORDS: dict[str, str] = {
    "ay": "a", "aye": "a",
    "bee": "b", "be": "b",
    "cee": "c", "see": "c", "sea": "c",
    "dee": "d",
    "ee": "e",
    "ef": "f", "eff": "f",
    "gee": "g",
    "aitch": "h", "haitch": "h",
    "eye": "i",
    "jay": "j",
    "kay": "k",
    "el": "l", "ell": "l",
    "em": "m", "emm": "m",
    "en": "n", "enn": "n",
    "oh": "o", "owe": "o",
    "pee": "p", "pea": "p",
    "cue": "q", "queue": "q",
    "ar": "r", "are": "r",
    "es": "s", "ess": "s",
    "tee": "t", "tea": "t",
    "you": "u", "yoo": "u",
    "vee": "v",
    "double-u": "w", "doubleu": "w",
    "ex": "x",
    "why": "y", "wye": "y",
    "zee": "z", "zed": "z",
}

# "double X" -> "XX"  (e.g. "double el" -> "ll")
DOUBLE_RE = re.compile(r"\bdouble[\s-]+([a-z]+)\b", re.IGNORECASE)


def _expand_doubles(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        token = m.group(1).lower()
        letter = LETTER_WORDS.get(token, token if len(token) == 1 else "")
        return letter * 2 if letter else m.group(0)
    return DOUBLE_RE.sub(repl, text)


def normalize_spelling(utterance: str) -> str:
    """Convert a spoken spelling attempt into a normalized lowercase letter sequence.

    Examples:
        "C A T"          -> "cat"
        "cee ay tee"     -> "cat"
        "double el o p"  -> "llop"
        "B, I, S, C, U, I, T"  -> "biscuit"
    """
    if not utterance:
        return ""

    text = utterance.lower()
    text = _expand_doubles(text)
    # Replace punctuation with spaces, then split.
    text = re.sub(r"[^a-z\s\-]", " ", text)
    tokens = [t for t in re.split(r"[\s\-]+", text) if t]

    out: list[str] = []
    for tok in tokens:
        if len(tok) == 1:
            out.append(tok)
            continue
        if tok in LETTER_WORDS:
            out.append(LETTER_WORDS[tok])
            continue
        # Unknown multi-char token: best-effort, treat each character as a letter
        # only if the whole token is purely alphabetic and short (handles cases
        # where Deepgram concatenates: "cat" -> "cat" -> "c","a","t").
        if tok.isalpha() and len(tok) <= 20:
            out.extend(list(tok))
    return "".join(out)


def check_spelling(utterance: str, target: str) -> bool:
    return normalize_spelling(utterance) == target.lower()
