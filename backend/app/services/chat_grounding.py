"""Deterministic claim checks. A real citation ID is necessary but never sufficient.

Two separate results per claim: citation integrity (IDs exist and were given to the model) and
evidence support (the cited reviews' text and sentiment labels back the wording).
shortcut: word overlap plus pipeline labels, not semantic entailment. It can reject a valid
paraphrase and can miss swapped relations; add an entailment model if evaluation shows that matters.
"""
import math
import re

from app.services.chat_routing import DIMENSION_PATTERNS, find_dimensions
from app.services.chat_text import canon, terms, words

TERM_COVERAGE = 0.6
COPY_WINDOW = 12
NEGATORS = {"not", "no", "never", "nobody", "none", "nothing", "cannot", "cant", "wont", "without", "hardly", "isnt", "arent", "wasnt", "werent", "dont", "doesnt", "lack", "lacks"}
NEGATIVE_WORDS = r"\b(complain\w*|dislik\w*|unhappy|dissatisf\w*|poor\w*|bad|dirty|filthy|rude|unhelpful|broken|crowded|expensive|overpriced|problems?|issues?|concerns?|lacks?|lacking|negative\w*|worst|worse|improv\w*|disappoint\w*|terrible|awful|horrible|useless|weak\w*|unsafe|smelly|slow|old|outdated)\b"
POSITIVE_WORDS = r"\b(appreciat\w*|prais\w*|like[ds]?|love[ds]?|happy|satisf\w*|good|great|excellent|clean|friendly|helpful|affordable|positive\w*|enjoy\w*)\b"
# Quantity words and the number of independent cited reviews each needs.
MANY = r"\b(frequent\w*|often|common\w*|many|multiple|several|consistent\w*|recurring|repeated\w*|widespread|generally|regularly)\b"
MOST = r"\b(most|majority|mostly|largely|overwhelming\w*)\b"
ALL = r"\b(all|every\w*|always|never|none|nobody|universal\w*)\b"


def strength(support: int) -> str:
    return ("insufficient" if support == 0 else "isolated" if support == 1 else "repeated" if support == 2
            else "common_theme" if support < 5 else "strong_pattern")


def numbers_in(text: str) -> list[tuple[float, bool]]:
    return [(float(n), bool(p)) for n, p in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|percent)?", text)]


def allowed_numbers(stats, key: str = "") -> tuple[set[float], set[float]]:
    """(plain values, percent values) present in the computed statistics."""
    plain, pct = set(), set()
    if isinstance(stats, dict):
        for name, value in stats.items():
            a, b = allowed_numbers(value, name)
            plain |= a
            pct |= b
    elif isinstance(stats, list):
        for value in stats:
            a, b = allowed_numbers(value, key)
            plain |= a
            pct |= b
    elif isinstance(stats, (int, float)) and not isinstance(stats, bool):
        (pct if "percent" in key else plain).add(float(stats))
    return plain, pct


def _negated_terms(text: str) -> tuple[set[str], set[str]]:
    """(terms asserted plainly, terms appearing within two words after a negator)."""
    tokens = words(text.replace("'", "").replace("’", ""))
    plain, negated = set(), set()
    for i, token in enumerate(tokens):
        bucket = negated if NEGATORS & set(tokens[max(0, i - 2):i]) else plain
        bucket.add(canon(token))
    return plain, negated


def _polarity(text: str) -> str | None:
    """Stance of a claim; a negator flips the sentiment word it precedes ("not satisfied")."""
    tokens = words(text.replace("'", "").replace("’", ""))
    seen = set()
    for i, token in enumerate(tokens):
        stance = ("negative" if re.fullmatch(NEGATIVE_WORDS, token) else
                  "positive" if re.fullmatch(POSITIVE_WORDS, token) else None)
        if stance:
            if NEGATORS & set(tokens[max(0, i - 2):i]):
                stance = "positive" if stance == "negative" else "negative"
            seen.add(stance)
    return seen.pop() if len(seen) == 1 else None


def _scoped_stats(stats: dict, claim_dims: list[str], polarity: str | None):
    """Only figures about the subject and stance the claim is talking about."""
    rows = stats.get("comparison") or stats.get("ranking") or ([stats] if "dimension" in stats else None)
    if rows is None:
        rows = [stats]
    elif claim_dims:
        rows = [r for r in rows if r.get("dimension") in claim_dims]
    elif len(rows) > 1:
        return []
    if not polarity:
        return rows
    opposite = "positive" if polarity == "negative" else "negative"
    return [{k: ({s: n for s, n in v.items() if s != opposite} if k == "sentiment_counts" else v)
             for k, v in row.items() if k != f"{opposite}_percent"} for row in rows]


def _subject_words(claim: str, dimensions: list[str]) -> set[str]:
    """Generic names of a dimension ("trainers", "equipment"): checked by label, not by overlap."""
    generic = r"equipments?|trainers?|staff|cleanliness|hygiene|pricing|price|membership|training|classes|atmosphere|environment|safety|maintenance|infrastructure|group"
    return {canon(w) for w in words(claim) if dimensions and re.fullmatch(generic, w)}


def _supports(record: dict, claim_dims: list[str], polarity: str | None) -> bool:
    """Does this review's labelled dimension/sentiment (or, unlabelled, its text) fit the claim?"""
    labels = record.get("dimensions") or []
    text = (record.get("original_review") or "").casefold()
    if claim_dims:
        matching = [m for m in labels if m.get("name") in claim_dims]
        if not matching:
            if not any(re.search(rf"\b({DIMENSION_PATTERNS[d]})\b", text) for d in claim_dims if d in DIMENSION_PATTERNS):
                return False
    else:
        matching = labels
    if polarity and matching:
        opposite = "positive" if polarity == "negative" else "negative"
        seen = {m.get("sentiment") for m in matching}
        if opposite in seen and not seen & {polarity, "mixed"}:
            return False
    return True


def _copies_review(claim: str, records: list[dict]) -> bool:
    claim_words = words(claim)
    windows = {tuple(claim_words[i:i + COPY_WINDOW]) for i in range(len(claim_words) - COPY_WINDOW + 1)}
    if not windows:
        return False
    for record in records:
        source = words(record.get("original_review") or "")
        if any(tuple(source[i:i + COPY_WINDOW]) in windows for i in range(len(source) - COPY_WINDOW + 1)):
            return True
    return False


def check_claim(text: str, review_ids: list[str], records: dict[str, dict], stats: dict, dimensions: list[str]) -> dict:
    ids = list(dict.fromkeys(review_ids))
    result = {"review_ids": ids, "citation_ok": False, "supported": False, "support_count": 0,
              "strength": "insufficient", "reason": ""}
    if not ids:
        return result | {"reason": "no_citations"}
    if any(rid not in records for rid in ids):
        return result | {"reason": "unknown_review_id"}
    result["citation_ok"] = True

    low = text.casefold()
    claim_dims = find_dimensions(low, dimensions)
    polarity = _polarity(low)
    plain, pct = allowed_numbers(_scoped_stats(stats, claim_dims, polarity))
    if any(value not in (pct if is_pct else plain) for value, is_pct in numbers_in(low)):
        return result | {"reason": "unsupported_number"}

    cited = [records[rid] for rid in ids]
    identifiers = [rid for rid in records] + [r.get("reviewer_name") for r in records.values()]
    if re.search(r"https?://|\breview[ _:#-]*id\b", low) or any(
            x and len(str(x)) > 2 and re.search(rf"(?<!\w){re.escape(str(x).casefold())}(?!\w)", low) for x in identifiers):
        return result | {"reason": "exposes_source"}
    if _copies_review(text, cited):
        return result | {"reason": "copies_review_text"}

    fitting = [r for r in cited if _supports(r, claim_dims, polarity)]
    if not fitting:
        return result | {"reason": "dimension_or_sentiment_mismatch"}

    specific = set(terms(low)) - _subject_words(low, claim_dims)
    specific = {t for t in specific if not re.fullmatch(MANY + "|" + MOST + "|" + ALL, t)}
    claim_plain, claim_negated = _negated_terms(low)
    supporting = []
    covered: set[str] = set()
    for record in fitting:
        evidence = " ".join([record.get("original_review") or ""] + [
            m.get("evidence") or "" for m in record.get("dimensions") or []])
        asserted, negated = _negated_terms(evidence)
        # A word the review only negates ("not clean") cannot back a plain claim of it, and vice versa.
        hits = {t for t in specific if (t in asserted and t not in claim_negated) or (t in negated and t in claim_negated)}
        # A negated claim needs a review that negates one of the same words.
        if NEGATORS & set(words(low.replace("'", ""))) and not negated & claim_negated:
            continue
        if hits or not specific:
            supporting.append(record)
            covered |= hits
    if specific and len(covered) < math.ceil(len(specific) * TERM_COVERAGE):
        return result | {"reason": "terms_not_in_evidence"}

    if not supporting:
        return result | {"reason": "terms_not_in_evidence"}
    if polarity and claim_dims:
        opposite = "positive" if polarity == "negative" else "negative"
        result["disputed"] = any(m.get("name") in claim_dims and m.get("sentiment") == opposite
                                 for r in records.values() for m in r.get("dimensions") or [])
    texts = {" ".join((r.get("original_review") or "").casefold().split()) or r.get("review_id") for r in supporting}
    support = len(texts)
    result |= {"support_count": support, "strength": strength(support)}
    if re.search(ALL, low) and claim_plain:
        return result | {"reason": "exaggerated_frequency"}
    if re.search(MOST, low):
        shares = [stats.get(f"{polarity}_percent")] if polarity else []
        if not any(isinstance(s, (int, float)) and s > 50 for s in shares):
            return result | {"reason": "exaggerated_frequency"}
    if re.search(MANY, low) and support < 3:
        return result | {"reason": "exaggerated_frequency"}
    return result | {"supported": bool(support), "reason": "" if support else "terms_not_in_evidence"}


def qualify(text: str, check: dict) -> str:
    """State how thin the evidence is, so one review never reads as a trend."""
    note = {"isolated": "based on a single review", "repeated": "mentioned in 2 reviews"}.get(check["strength"])
    if check.get("disputed") and note:
        note += "; other reviews say otherwise"
    return f"{text.rstrip().rstrip('.')} ({note})." if note else text
