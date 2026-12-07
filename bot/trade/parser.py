"""Reads trade posts like

    O: AK Redline, 2x gold bar
    F: Karambit / 50 gems

O: (offer) = what the user gives, F: (for) = what the user wants for it.
"""
import re

LINE = re.compile(r"^\s*(o|offer|f|for|w|want)\s*[:=]\s*(.+)$", re.IGNORECASE)
QTY = re.compile(r"^(\d+\s*[x×]\s*|[x×]\s*\d+\s+)|(\s*[x×]\s*\d+|\s+\d+\s*[x×])$", re.IGNORECASE)


def normalize(item: str) -> str:
    """'2x Gold Bars ' -> 'gold bar'. Same item written differently should match."""
    s = item.strip().lower()
    s = QTY.sub("", s).strip()
    s = re.sub(r"[^\w\s\-]", " ", s)       # drop punctuation, keep letters/digits/-
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > 3 and s.endswith("s") and not s.endswith("ss"):
        s = s[:-1]                           # very simple plural: bars -> bar
    return s


def split_items(text: str) -> list[str]:
    parts = re.split(r",|;|/|\+|\band\b|\bund\b", text, flags=re.IGNORECASE)
    items = []
    for p in parts:
        n = normalize(p)
        if n and n not in items and len(n) <= 60:
            items.append(n)
    return items


def parse(message: str) -> tuple[list[str], list[str]]:
    """Returns (offers, wants). Both empty if the message is not a trade post."""
    offers, wants = [], []
    for line in message.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        target = offers if m.group(1).lower() in ("o", "offer") else wants
        for item in split_items(m.group(2)):
            if item not in target:
                target.append(item)
    return offers, wants
