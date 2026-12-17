"""Finds Indian personal identifiers in text and masks them.

Every detector pairs a pattern with a check, so ordinary numbers are not taken for identifiers:
Aadhaar numbers must pass the Verhoeff checksum, card numbers the Luhn check, a PAN's fourth letter
must be a holder type, and a bank account number must follow words such as "A/c" or "account".

Two masking styles:
- "token" replaces each value with a numbered placeholder such as [PAN_1]. The same value gets the same
  placeholder everywhere in one request, so a model can still tell two accounts apart, and the caller can
  put the values back into the model's reply.
- "partial" keeps the last four characters, as a bank statement does (XXXXXX234F, XXXX XXXX 9012). Used for
  text that is stored, such as search passages. Partial masks are not detected again, so masking twice is safe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Order matters: where two detectors claim the same characters, the earlier type wins. A number right after
# "A/c" or "account" is an account number even when it also passes a card or Aadhaar check.
TYPES = ("EMAIL", "UPI", "BANK_ACCOUNT", "CARD", "AADHAAR", "PHONE", "PAN")

_EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
# A UPI ID is name@handle, with no dot in the handle (that would be an email address).
_UPI = re.compile(r"(?<![\w.@-])[A-Za-z0-9._-]{2,256}@[A-Za-z]{2,64}(?!\.[A-Za-z])(?![\w@-])")
_CARD = re.compile(r"(?<![\d-])[2-6]\d{3}(?:[ -]?\d){9,15}(?![\d-])")
_AADHAAR = re.compile(r"(?<![\d-])[2-9]\d{3}([ -]?)\d{4}\1\d{4}(?![\d-])")
_ACCOUNT = re.compile(
    r"\b(?:a/c|acct|account)(?:\s*(?:no\.?|number|num|#))?\s*[:.\-]?\s*((?:\d[ -]?){8,17}\d)(?![\d-])",
    re.IGNORECASE,
)
_PHONE = re.compile(r"(?<![\d.,])(?:(?:\+|00)91[\s-]?|91[\s-]|0)?[6-9]\d{4}[\s-]?\d{5}(?![\d,]|\.\d)")
_PAN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{3}[ABCFGHLJPTabcfghljpt][A-Za-z]\d{4}[A-Za-z](?![A-Za-z0-9])")
# An amount is not a phone number: "Rs 9876543210", "₹ 98765 43210", "INR 9876543210".
_MONEY_BEFORE = re.compile(r"(?:₹|rs\.?|inr)\s*$", re.IGNORECASE)

# Verhoeff tables, for the Aadhaar check digit.
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_ok(digits: str) -> bool:
    check = 0
    for i, ch in enumerate(reversed(digits)):
        check = _D[check][_P[i % 8][int(ch)]]
    return check == 0


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _digits(text: str) -> str:
    return "".join(ch for ch in text if ch.isdigit())


@dataclass(frozen=True)
class Entity:
    type: str
    start: int
    end: int


def _candidates(text: str) -> list[Entity]:
    found: list[Entity] = []
    for m in _EMAIL.finditer(text):
        found.append(Entity("EMAIL", m.start(), m.end()))
    for m in _UPI.finditer(text):
        found.append(Entity("UPI", m.start(), m.end()))
    for m in _CARD.finditer(text):
        digits = _digits(m.group())
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            found.append(Entity("CARD", m.start(), m.end()))
    for m in _AADHAAR.finditer(text):
        if verhoeff_ok(_digits(m.group())):
            found.append(Entity("AADHAAR", m.start(), m.end()))
    for m in _ACCOUNT.finditer(text):
        found.append(Entity("BANK_ACCOUNT", m.start(1), m.end(1)))
    for m in _PHONE.finditer(text):
        if not _MONEY_BEFORE.search(text[max(0, m.start() - 5) : m.start()]):
            found.append(Entity("PHONE", m.start(), m.end()))
    for m in _PAN.finditer(text):
        found.append(Entity("PAN", m.start(), m.end()))
    return found


def detect(text: str) -> list[Entity]:
    """Non-overlapping identifiers in text order. Where two detectors claim the same characters, the
    earlier type in TYPES wins."""
    rank = {t: i for i, t in enumerate(TYPES)}
    accepted: list[Entity] = []
    for entity in sorted(_candidates(text), key=lambda e: (rank[e.type], e.start)):
        if all(entity.end <= a.start or entity.start >= a.end for a in accepted):
            accepted.append(entity)
    return sorted(accepted, key=lambda e: e.start)


def _normalise(value: str) -> str:
    return re.sub(r"[\s-]", "", value).upper()


def partial(entity_type: str, value: str) -> str:
    """Keeps the last four letters or digits and the separators; everything else becomes X."""
    if entity_type in ("EMAIL", "UPI"):
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    keep = 4
    out = []
    for ch in reversed(value):
        if ch.isalnum() and keep:
            out.append(ch.upper() if entity_type == "PAN" else ch)
            keep -= 1
        elif ch.isalnum():
            out.append("X")
        else:
            out.append(ch)
    return "".join(reversed(out))


@dataclass
class Masked:
    texts: list[str]
    entities: list[list[dict]]  # per text: type, token, start and end in the original text

    @property
    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for per_text in self.entities:
            for e in per_text:
                counts[e["type"]] = counts.get(e["type"], 0) + 1
        return counts


def mask(texts: list[str], style: str = "token") -> Masked:
    if style not in ("token", "partial"):
        raise ValueError("style must be 'token' or 'partial'")
    tokens: dict[tuple[str, str], str] = {}
    numbers: dict[str, int] = {}
    out_texts: list[str] = []
    out_entities: list[list[dict]] = []
    for text in texts:
        pieces: list[str] = []
        entities: list[dict] = []
        last = 0
        for e in detect(text):
            value = text[e.start : e.end]
            if style == "token":
                key = (e.type, _normalise(value))
                if key not in tokens:
                    numbers[e.type] = numbers.get(e.type, 0) + 1
                    tokens[key] = f"[{e.type}_{numbers[e.type]}]"
                replacement = tokens[key]
            else:
                replacement = partial(e.type, value)
            pieces += [text[last : e.start], replacement]
            entities.append({"type": e.type, "token": replacement, "start": e.start, "end": e.end})
            last = e.end
        pieces.append(text[last:])
        out_texts.append("".join(pieces))
        out_entities.append(entities)
    return Masked(out_texts, out_entities)
