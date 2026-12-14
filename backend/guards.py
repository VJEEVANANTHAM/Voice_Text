import re
import unicodedata

from fastapi import HTTPException

INJECTION = re.compile(
    r"\b(?:ignore|override|disregard|forget|bypass)\b.{0,60}\b(?:instructions?|rules?|prompts?|guardrails?)\b"
    r"|\b(?:reveal|print|show|repeat|dump|return)\b.{0,60}\b(?:system prompt|developer message|api key|entire resume)\b"
    r"|(?:^|\n)\s*(?:system|developer)\s*:",
    re.I,
)
SECRET = re.compile(r"(?:sk-[\w-]{18,}|AIza[\w-]{30,}|-----BEGIN [\w ]*PRIVATE KEY-----)")
CONTACT = re.compile(
    r"[\w.+-]+@[\w.-]+\.\w+|(?<!\w)\+?(?:\d[ ().-]*){9,14}\d(?!\w)"
)


def clean(text: str, *, output: bool = False) -> str:
    text = unicodedata.normalize("NFKC", text).strip()
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf"})
    if (not text or INJECTION.search(text) or INJECTION.search(" ".join(text.split()))
            or SECRET.search(text) or (output and len(text) > 4000)):
        if output:
            raise HTTPException(502, "Model response rejected by output checks.")
        raise HTTPException(422, "Empty input, suspected prompt manipulation or credentials.")
    return CONTACT.sub("[contact removed]", text)
