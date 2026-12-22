"""Conservative cleaning for LLM input: fix encoding noise, never touch wording."""

import html
import re
import unicodedata
from collections import Counter

# Only things shaped like real tags, so "<3" and "wait < 5 min" survive.
_BREAK_TAG = re.compile(r"<\s*(?:br\s*/?|/p|/div|/li)\s*>", re.I)
_TAG = re.compile(
    r"</?(?:a|b|i|u|p|br|hr|em|strong|span|div|ul|ol|li|img|font|small|h[1-6])(?:\s[^<>]*)?/?>", re.I
)
_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"]*[^\s<>\".,;:!?)\]]", re.I)
# Excludes \t \n \r. ZWJ/ZWNJ are deliberately kept: emoji sequences and Indic scripts need them.
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b\u2060\ufeff]")
_LONG_RUN = re.compile(r"([^\W\d_]|[!?.])\1{10,}")


def clean_text(text: str, stats: Counter | None = None) -> str:
    stats = Counter() if stats is None else stats

    def step(name: str, new: str) -> None:
        nonlocal text
        if new != text:
            stats[name] += 1
            text = new

    step("html_entities_decoded", html.unescape(text))
    step("html_tags_removed", _TAG.sub("", _BREAK_TAG.sub("\n", text)))
    step("escaped_characters_fixed", text.replace("\\r\\n", "\n").replace("\\n", "\n")
         .replace("\\t", " ").replace('\\"', '"').replace("\\'", "'"))
    step("unicode_normalized", unicodedata.normalize("NFKC", text))
    step("control_characters_removed", _CONTROL.sub("", text))
    step("urls_replaced", _URL.sub("[URL]", text))
    step("repeated_characters_capped", _LONG_RUN.sub(lambda m: m[1] * 10, text))
    text_before = text
    text = re.sub(r"\r\n?|[\u2028\u2029]", "\n", text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if text != text_before:
        stats["whitespace_normalized"] += 1
    return text
