"""Deterministic question routing: intent, dimensions, sentiment and follow-up resolution."""
import re
from dataclasses import dataclass, field, replace
from datetime import date
from difflib import get_close_matches

from app.schemas.analysis import DIMENSIONS
from app.services.chat_text import STOPWORDS, terms, words

(EQUIPMENT, STAFF, CLEAN, PRICE, CROWD, TRAINING, CLASSES, ATMOSPHERE, SAFETY, EXPERIENCE) = DIMENSIONS

# Keyword patterns per dimension. Words here both route questions and mark a claim's subject.
DIMENSION_PATTERNS = {
    EQUIPMENT: r"equipments?|machines?|machinery|infrastructure|treadmills?|dumbbells?|weights",
    STAFF: r"trainers?|staff|coach(es)?|instructors?|receptionists?",
    CLEAN: r"clean(liness|ly|ed|ing)?|unclean|dirty|filthy|hygien(e|ic)|unhygienic|washrooms?|toilets?|restrooms?|showers?|smell(s|y)?",
    PRICE: r"pric(e|es|ing|ey)|fees?|costs?|costly|expensive|affordable|cheap|overpriced|memberships?",
    CROWD: r"crowd(s|ed|ing)?|overcrowd(ed|ing)|waiting|wait times?|queues?|rush|peak hours?",
    TRAINING: r"training|coaching",
    CLASSES: r"classes|group (class|session|activit(y|ies))|zumba|yoga|aerobics",
    ATMOSPHERE: r"atmosphere|ambien(ce|t)|ambiance|environment|vibe|music",
    SAFETY: r"safety|unsafe|safe|maintenance|maintained",
    EXPERIENCE: r"overall experience",
}
_VOCAB = sorted({
    "equipment", "machines", "trainers", "trainer", "staff", "cleanliness", "hygiene", "clean", "pricing", "price",
    "membership", "crowd", "crowding", "waiting", "training", "classes", "atmosphere", "ambience", "environment",
    "safety", "maintenance", "complaints", "complaint", "compare", "percentage", "average", "rating",
})

# Requests for individual reviews or reviewer details, which answers never contain.
RESTRICTED = r"\b(reviewers? (names?|details|links?)|names? of (the )?reviewers?|review (ids?|links?)|verbatim|(raw|full|exact) reviews?|print (all|the) reviews?)\b"
ADVICE_TOPIC = r"\b(work ?outs?|exercises?|diets?|nutrition|supplements?|protein|calories?|routine|meal ?plan|lose weight|weight loss|build muscle|steroids?|creatine)\b"
ADVICE_ASK = r"\b(should i|how (do|can|should) i|what should i|recommend me|best way to)\b"
EXTERNAL = r"\b(weather|politics|election|stock price|news|recipe|movie|cricket|football)\b"
REVIEW_FRAME = r"\b(reviews?|reviewers?|customers?|members?|people|users?|feedback|complain\w*|sentiment|ratings?|stars?|say|said|think|feel|mention\w*|report(ed)?)\b"
GYM_SCOPE = r"\b(gym|owner|management|worst|fix|priorit\w*|strengths?|weakness\w*|issues?|problems?|improvements?|appreciat\w*|negative|positive)\b"
NEGATIVE = r"\b(complain\w*|dislik\w*|negative\w*|problems?|issues?|weak\w*|unhappy|fix|priorit\w*|wrong|bad|worst|improvements?|needs? to improve|requiring)\b"
POSITIVE = r"\b(appreciat\w*|likes?|loved?|loves|positive\w*|strengths?|best|enjoy\w*|prais\w*|good|great)\b"
COMPARE = r"\b(compare[ds]?|comparison|versus|vs|difference between|better|worse|worst)\b|\bwhich\b.*\b(more|less)\b|\b(more|less)\b.*\bthan\b"
RANKING = r"\b(which|what)\b.*\b(dimensions?|areas?|aspects?|categor(y|ies))\b.*\b(most|least|highest|lowest|worst|best|biggest|improv\w*|requir\w*)\b|\b(most|highest|biggest)\b.*\b(negative|positive)\b.*\b(dimension|area|aspect|feedback)\b"
TIME = r"\b(over time|trends?|trending|improved|improving|declin\w*|monthly|quarterly|month|quarter|this year|last year|increas\w*|decreas\w*|got (better|worse))\b"
RATING = r"\b(ratings?|stars?)\b"
STATS = r"\b(how many|number of|percent\w*|count|total|share|proportion|distribution|breakdown|statistics|average)\b|%"
THEMES = r"\b(themes?|recurring|patterns?|common(ly)?)\b"
OVERALL = r"\b(overall|in general|perform\w*|summar\w*|perception|how is the gym|what do (customers|members|people) think)\b"
# A question that leans on the previous turn for its subject.
FOLLOW_UP = r"^(and|what about|how about|also)\b|^why\??$|\b(it|that|this one|they|them|those|these|both|the same|the other)\b|^which( one)? is (worse|better)"


@dataclass(frozen=True)
class Route:
    intent: str
    dimensions: list[str] = field(default_factory=list)
    sentiment: str | None = None
    follow_up: bool = False


@dataclass(frozen=True)
class QueryPlan:
    """Normalized request contract consumed by capability selection and answer stages."""
    intent: str
    entities: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    dimensions: list[str] = field(default_factory=list)
    time_period: dict[str, str | None] = field(default_factory=dict)
    sentiment: str | None = None
    comparison: list[str] = field(default_factory=list)
    operation: str = "summarize"
    follow_up: bool = False


@dataclass(frozen=True)
class CapabilitySelection:
    name: str
    supported: bool = True
    reason: str = ""


def _time_period(question: str) -> dict[str, str | None]:
    """Extract an explicit month/year window; absent bounds remain open."""
    q = question.casefold()
    months = {name: i for i, name in enumerate(("january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december"), 1)}
    month_pattern = "|".join(months)
    found = re.findall(rf"\b({month_pattern})\s+(20\d{{2}})\b", q)
    if found:
        values = [f"{year}-{months[name]:02d}" for name, year in found]
        return {"start": min(values), "end": max(values)}
    found = re.findall(r"\b(20\d{2})(?:-(0[1-9]|1[0-2]))?\b", q)
    if found:
        values = [f"{year}-{month or '01'}" for year, month in found]
        has_month = any(month for _, month in found)
        return {"start": min(values) if has_month else f"{min(year for year, _ in found)}-01",
                "end": max(values) if has_month else f"{max(year for year, _ in found)}-12"}
    year = date.today().year
    if "last year" in q:
        return {"start": f"{year - 1}-01", "end": f"{year - 1}-12"}
    if "this year" in q:
        return {"start": f"{year}-01", "end": f"{year}-12"}
    return {}


def understand(question: str, history: list[dict], available: list[str]) -> QueryPlan:
    """Build the explicit query plan used by all downstream chat stages."""
    routed = route(question, history, available)
    q = normalize(question)
    topics = topic_terms(q)
    operation = ("recommend" if re.search(r"\b(priorit\w*|fix first|what should the gym improve|recommend\w*)\b", q) else
                 "compare" if routed.intent == "comparison" else
                 "trend" if routed.intent == "trend" else
                 "rank" if routed.intent == "ranking" else
                 "count" if routed.intent in {"statistics", "rating"} else
                 "extract" if routed.intent in {"topic", "themes"} else
                 "retrieve" if routed.intent in {"topic", "dimension", "multi_dimension", "themes"} else "summarize")
    entities = list(dict.fromkeys([*routed.dimensions, *topics]))
    return QueryPlan(routed.intent, entities, topics, routed.dimensions, _time_period(question), routed.sentiment,
                     routed.dimensions if routed.intent == "comparison" else [], operation, routed.follow_up)


def select_capability(plan: QueryPlan) -> CapabilitySelection:
    """Choose one supported operation before collecting evidence or generating text."""
    if plan.intent in {"unsupported", "restricted"}:
        return CapabilitySelection("safe_fallback", False, "outside_scope")
    if plan.intent in {"ambiguous", "ambiguous_comparison"}:
        return CapabilitySelection("clarification", False, "missing_subject")
    if plan.operation == "recommend":
        return CapabilitySelection("evidence_based_recommendation")
    if plan.operation == "extract":
        return CapabilitySelection("topic_extraction")
    if plan.operation in {"count", "rank", "trend", "compare"}:
        return CapabilitySelection("existing_analytics")
    if plan.intent in {"dimension", "multi_dimension"}:
        return CapabilitySelection("dimension_report")
    if plan.intent in {"topic", "themes", "overall", "overall_positive", "overall_negative"}:
        return CapabilitySelection("review_retrieval")
    return CapabilitySelection("safe_fallback", False, "no_matching_capability")


def normalize(question: str) -> str:
    """Lowercase and repair close misspellings of the words routing depends on."""
    out = []
    for token in re.findall(r"[a-z]+|\d+|%", question.casefold()):
        if len(token) >= 5 and token not in _VOCAB and token not in STOPWORDS:
            match = get_close_matches(token, _VOCAB, n=1, cutoff=0.85)
            token = match[0] if match else token
        out.append(token)
    return " ".join(out)


def find_dimensions(text: str, available: list[str]) -> list[str]:
    """Dimensions named in the text, in order of mention, limited to ones in the dataset."""
    found = []
    for name in available:
        pattern = DIMENSION_PATTERNS.get(name)
        full = re.search(re.escape(name.casefold().replace("and ", "")), text.replace("and ", ""))
        match = re.search(rf"\b({pattern})\b", text) if pattern else None
        if full or match:
            found.append(((full or match).start(), name))
    return [name for _, name in sorted(found)]


def topic_terms(question: str) -> list[str]:
    """Words naming something more specific than a dimension ("parking", "cold")."""
    text = question.casefold()
    for name in DIMENSIONS:
        text = text.replace(name.casefold(), " ")
    return terms(re.sub(rf"\b({'|'.join(DIMENSION_PATTERNS.values())})\b", " ", text))


def _sentiment(q: str) -> str | None:
    negative, positive = bool(re.search(NEGATIVE, q)), bool(re.search(POSITIVE, q))
    return None if negative == positive else "negative" if negative else "positive"


def _standalone(q: str, available: list[str]) -> Route:
    dims = find_dimensions(q, available)
    sentiment = _sentiment(q)
    framed = bool(re.search(REVIEW_FRAME, q))
    if re.search(RESTRICTED, q):
        return Route("restricted")
    if re.search(EXTERNAL, q) or (not framed and (re.search(ADVICE_TOPIC, q) or re.search(ADVICE_ASK, q))):
        return Route("unsupported")
    scoped = bool(dims) or framed or bool(re.search(GYM_SCOPE, q))
    if re.search(TIME, q) and (scoped or "sentiment" in q):
        return Route("trend", dims, sentiment)
    if re.search(RANKING, q):
        return Route("ranking", dims, sentiment)
    if re.search(COMPARE, q):
        if len(dims) >= 2:
            return Route("comparison", dims, sentiment)
        if re.search(r"\b(which|compare|versus|vs)\b", q):
            return Route("ambiguous_comparison", dims, sentiment)
    if re.search(RATING, q) and (re.search(STATS, q) or re.search(r"\bwhat (is|are) the\b", q)):
        return Route("rating", dims, sentiment)
    if re.search(STATS, q) and scoped:
        return Route("statistics", dims, sentiment)
    if len(dims) >= 2:
        return Route("multi_dimension", dims, sentiment)
    if dims:
        return Route("dimension", dims, sentiment)
    if not scoped:
        return Route("unsupported")
    if re.search(THEMES, q) and not sentiment:
        return Route("themes")
    if sentiment:
        return Route(f"overall_{sentiment}", [], sentiment)
    if re.search(OVERALL, q):
        return Route("overall")
    if terms(q):
        return Route("topic")
    return Route("overall") if framed or re.search(r"\bgym\b", q) else Route("ambiguous")


def route(question: str, history: list[dict], available: list[str]) -> Route:
    """Only the user's own earlier turns supply missing context; assistant text is never trusted."""
    q = normalize(question)
    current = _standalone(q, available)
    leans = bool(re.search(FOLLOW_UP, q)) and not find_dimensions(q, available)
    # "Compare it with equipment" names one side; the other comes from history.
    half_comparison = current.intent == "ambiguous_comparison"
    what_about = bool(re.search(r"^(and|what about|how about)\b", q))
    names_subject = bool(re.search(r"\bgym\b", q)) and current.intent not in {"unsupported", "ambiguous"}
    if current.intent == "restricted" or names_subject or not (leans or half_comparison or what_about):
        return current
    if current.intent == "unsupported" and (re.search(ADVICE_TOPIC, q) or re.search(EXTERNAL, q)):
        return current

    # A pronoun with its own subject ("do they have a pool?") is a new question, not a follow-up.
    if not current.dimensions and not half_comparison and topic_terms(q) and current.intent in {"unsupported", "topic"}:
        return Route("topic", [], current.sentiment)

    previous: list[Route] = []
    dims: list[str] = []
    for message in reversed(history):
        if message.get("role") != "user":
            continue
        earlier = _standalone(normalize(message.get("content", "")), available)
        previous.append(earlier)
        dims += [d for d in earlier.dimensions if d not in dims]
    if not previous:
        return current if current.dimensions or half_comparison else Route("ambiguous")

    if half_comparison or (re.search(COMPARE, q) and len(current.dimensions) < 2):
        pair = list(current.dimensions) + [d for d in dims if d not in current.dimensions]
        if len(pair) < 2:
            return Route("ambiguous_comparison", pair, current.sentiment)
        return Route("comparison", pair[:2], current.sentiment, True)
    last = next((r for r in previous if r.intent not in {"unsupported", "ambiguous", "ambiguous_comparison"}), None)
    if last is None:
        return current if current.dimensions else Route("ambiguous")
    if current.dimensions:
        sentiment = current.sentiment or last.sentiment
        intent = current.intent if current.intent != "dimension" or last.intent not in {"statistics", "trend"} else last.intent
        return Route(intent, current.dimensions, sentiment, True)
    sentiment = current.sentiment or last.sentiment
    if current.intent in {"trend", "statistics", "rating"}:
        return replace(current, dimensions=last.dimensions, sentiment=sentiment, follow_up=True)
    return replace(last, sentiment=sentiment, follow_up=True)
