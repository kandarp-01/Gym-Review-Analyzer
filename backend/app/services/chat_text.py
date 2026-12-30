"""Shared word handling for chat routing, retrieval and claim checks."""
import re

# Words that mean the same thing AND carry the same polarity. Never add antonyms to a group.
SYNONYMS = [
    ("dirty", "filthy", "unclean", "unhygienic"),
    ("clean", "cleanliness", "cleanly", "hygienic", "hygiene", "spotless", "tidy"),
    ("friendly", "nice", "polite", "courteous", "welcoming"),
    ("helpful", "supportive", "cooperative"),
    ("rude", "impolite", "arrogant", "unhelpful"),
    ("knowledgeable", "experienced", "expert", "skilled"),
    ("trainer", "coach", "instructor"),
    ("equipment", "machine", "machinery"),
    ("broken", "damaged", "faulty", "defective"),
    ("crowded", "crowd", "crowding", "packed", "overcrowded", "rush"),
    ("expensive", "costly", "overpriced", "pricey"),
    ("affordable", "cheap", "reasonable"),
    ("wait", "waiting", "queue"),
    ("guide", "guidance", "guiding"),
    ("old", "outdated"),
    ("price", "pricing", "fee", "cost"),
    ("washroom", "toilet", "restroom", "bathroom"),
    ("atmosphere", "ambience", "ambiance", "environment", "vibe"),
]


def stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s", "ly"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)]
            break
    # "machine" and "machines" must land on the same stem.
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


_CANON = {stem(word): stem(group[0]) for group in SYNONYMS for word in group}

STOPWORDS = frozenset("""a about above all also am an and any are area areas as at be because been being both but by can
common compare could customer customers did do does doing dimension feedback feel for from get gym had has have how i if
in into is it its main major many may me mention mentioned mentions member members more most much my no not of on one or
other our out over people report review reviewer reviewers reviews say says said should so some such tell than that the
their them then there these they thing things think this those to too up us very was we were what when where which who
why will with would you your overall general generally biggest top
appreciate appreciated appreciates like liked likes love loved praise praised enjoy enjoyed value valued values good great
best positive strength strengths satisfied satisfaction happy bad worst worse better negative complain complained
complains complaint complaints problem problems issue issues dislike unhappy weakness weaknesses improve improvement
improvements requiring require needs need describe described note noted notes report reports reported highlight
highlighted express expressed consider considered find found several frequently often recurring multiple consistently
perceive perceived perception regarding concern concerns experience facility facilities place level quality
related relating please show give tell list summarize summarise summary currently now first fix prioritize prioritise
priority unhappy happy why where worth saying know want anything everything reason reasons trend sentiment percentage
rating perform performing performance compare comparison versus between difference weak strong provide provides
provided providing offer offers offered analyzed analysed total number count percentage percent distribution
average breakdown statistic statistics share proportion star stars getting got lately recent recently latest new least fewest
lowest highest discussed reviewed mentioning owner management""".split())
STOP_STEMS = frozenset(stem(w) for w in STOPWORDS)


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.casefold())


def canon(word: str) -> str:
    stemmed = stem(word)
    return _CANON.get(stemmed, stemmed)


def terms(text: str) -> list[str]:
    """Content words only: stemmed, synonym-folded, filler removed."""
    return [canon(w) for w in words(text) if len(w) > 2 and w not in STOPWORDS and stem(w) not in STOP_STEMS]
