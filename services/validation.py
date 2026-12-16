import re

PHONE_CHARS = re.compile(r"^\+?[0-9()\-\s]+$")
NON_DIGITS = re.compile(r"\D")


def clean_name(raw: str) -> str | None:
    cleaned = " ".join(raw.split()).strip()
    if not (2 <= len(cleaned) <= 80):
        return None
    if any(ch.isdigit() for ch in cleaned):
        return None
    return cleaned


def normalize_phone(raw: str) -> str | None:
    value = raw.strip()
    if not value or len(value) > 20 or not PHONE_CHARS.match(value):
        return None
    digits = NON_DIGITS.sub("", value)
    if not (9 <= len(digits) <= 15):
        return None
    if value.startswith("+"):
        return "+" + digits
    if len(digits) == 11 and digits.startswith("48"):
        return "+" + digits
    if len(digits) == 9:
        return "+48" + digits
    return "+" + digits
