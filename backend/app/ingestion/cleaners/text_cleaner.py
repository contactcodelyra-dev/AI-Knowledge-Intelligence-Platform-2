import re
import unicodedata


def clean_text(text: str) -> str:
    """Normalize unicode, collapse excessive whitespace, and strip control characters."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    # Remove null bytes and non-printable control chars except newlines/tabs
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Collapse multiple spaces/tabs on a line
    text = re.sub(r"[ \t]+", " ", text)
    # Collapse 3+ consecutive newlines to 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(lines).strip()
