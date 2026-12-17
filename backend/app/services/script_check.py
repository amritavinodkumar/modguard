"""Script support check (NOT language identification).

Counts the Unicode script of every *letter* in a comment (emoji, digits, punctuation and
combining marks are ignored). The offensive-language model was trained on Tamil script,
Latin script (Tanglish / English) and mixes of the two, so:

- only TAMIL and/or LATIN letters  -> "supported"
- any other script present         -> "unsupported" (Malayalam, Devanagari, ...)
- no letters at all                -> "no_letters"  (emoji / numbers only; rules + spam model only)

It cannot tell Tanglish from English or from any other Latin-script language.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field

SUPPORTED_SCRIPTS = {"TAMIL", "LATIN"}


def _script(ch: str) -> str:
    name = unicodedata.name(ch, "")
    if not name:
        return "UNKNOWN"
    if "LATIN" in name.split():  # also covers e.g. "LATIN SMALL LETTER E WITH ACUTE"
        return "LATIN"
    return name.split()[0]


@dataclass
class ScriptCheck:
    status: str  # supported | unsupported | no_letters
    scripts: dict[str, int] = field(default_factory=dict)

    @property
    def unsupported_scripts(self) -> list[str]:
        return sorted(s for s in self.scripts if s not in SUPPORTED_SCRIPTS)

    def describe(self) -> str:
        if self.status == "no_letters":
            return "no letters"
        return "+".join(s.lower() for s in sorted(self.scripts))


def check(text: str) -> ScriptCheck:
    # NFKC folds stylised letters (fullwidth, mathematical bold) to their plain form.
    t = unicodedata.normalize("NFKC", text or "")
    counts = Counter(_script(ch) for ch in t if ch.isalpha())
    if not counts:
        return ScriptCheck("no_letters", {})
    status = "supported" if set(counts) <= SUPPORTED_SCRIPTS else "unsupported"
    return ScriptCheck(status, dict(counts))
