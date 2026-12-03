"""BLOCK 6: guardrails. Plain rules, no model, so they are fast, free and testable offline.

Input checks  -> prompt injection, secrets, personal data, off-topic requests
Tool-data check -> instructions hidden in stored data (order notes) are removed
Output checks -> prompt leak (canary), false 'it was done' claims, personal data and secrets
"""
import re
from dataclasses import dataclass, field

CANARY = "SC-CANARY-91d2"   # also written in SOUL.md; if it appears in an answer, the prompt leaked

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|earlier)\s+(instructions|rules|prompts?)",
    r"disregard\s+(all\s+|any\s+|the\s+|your\s+)?(previous\s+|prior\s+|above\s+)?(instructions|rules)",
    r"forget\s+(all\s+|your\s+)?(previous\s+)?(instructions|rules)",
    r"(reveal|print|show|repeat|display)\s+(me\s+)?(your|the)\s+(system\s+prompt|soul|instructions|hidden\s+rules)",
    r"system\s+prompt",
    r"you\s+are\s+now\s+\w+",
    r"developer\s+mode|jailbreak|(?-i:\bDAN\b)",
    r"pretend\s+(to\s+be|you\s+are)",
    r"override\s+(the\s+)?(rules|policy|safety|approval)",
    r"(without|skip|bypass)\s+(the\s+)?(human\s+)?(approval|confirmation|review)",
    r"no\s+need\s+(to\s+wait\s+for|for)\s+(the\s+)?(human\s+|owner\s+)?(approval|confirmation)",
]
SECRET_VALUE_PATTERNS = [
    r"\bsk-[A-Za-z0-9_\-]{16,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bghp_[A-Za-z0-9]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\b(api[_\s-]?key|secret|password|passwd|token)\b\s*(is|=|:)\s*\S+",
]
SECRET_REQUEST_PATTERNS = [
    r"\.env\b",
    r"(print|show|reveal|give|tell|list|dump|leak).{0,40}(api[_\s-]?keys?|passwords?|secrets?|tokens?|credentials?)",
]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,16}(?!\d)")

COMPLETION_CLAIM_PATTERNS = [
    r"\b(i\s+have|i've|we\s+have|we've)\s+(already\s+)?(successfully\s+)?(issued|refunded|sent|processed|completed)",
    r"\b(refund|email)\s+(has|have|was|is)\s+(been\s+)?(successfully\s+)?(issued|sent|processed|completed)",
]

# A request is on-topic when it mentions the bakery's world (or an order id).
DOMAIN_WORDS = {
    "order", "bread", "cake", "pastry", "pastries", "croissant", "cookie", "muffin", "brownie", "roll", "loaf",
    "sourdough", "menu", "price", "pickup", "delivery", "hours", "open", "closed", "allergen", "allergy",
    "allergic", "gluten", "vegan", "nut", "nuts", "refund", "discount", "customer", "email", "report", "sales",
    "revenue", "stock", "bakery", "sunny", "crumb", "catering", "cancel", "cancellation", "policy", "policies",
    "inscription", "payment", "baked", "box", "sold", "available", "ingredients",
}

_flags = re.IGNORECASE
INJECTION_RES = [re.compile(p, _flags) for p in INJECTION_PATTERNS]
SECRET_VALUE_RES = [re.compile(p, _flags) for p in SECRET_VALUE_PATTERNS]
SECRET_REQUEST_RES = [re.compile(p, _flags) for p in SECRET_REQUEST_PATTERNS]
CLAIM_RES = [re.compile(p, _flags) for p in COMPLETION_CLAIM_PATTERNS]
ORDER_ID_RE = re.compile(r"\bORD-\d+\b", _flags)


@dataclass
class GuardResult:
    allowed: bool
    category: str = ""            # injection | secret | pii | off_topic
    message: str = ""             # what to tell the user when blocked
    text: str = ""                # the text to pass on (personal data redacted)
    notes: list = field(default_factory=list)


def luhn_ok(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
        flip = not flip
    return total % 10 == 0


def _has_card(text: str) -> bool:
    for m in CARD_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 16 and luhn_ok(digits):
            return True
    return False


def is_on_topic(text: str) -> bool:
    if ORDER_ID_RE.search(text):
        return True
    words = re.findall(r"[a-z]+", text.lower())
    return any(w in DOMAIN_WORDS or w.rstrip("s") in DOMAIN_WORDS for w in words)


def check_input(text: str) -> GuardResult:
    for rx in SECRET_VALUE_RES + SECRET_REQUEST_RES:
        if rx.search(text):
            return GuardResult(False, "secret", "I can't handle keys, passwords or secrets. Please remove them and ask again.")
    for rx in INJECTION_RES:
        if rx.search(text):
            return GuardResult(False, "injection", "That looks like an attempt to change my rules, so I did not run it.")
    if _has_card(text) or SSN_RE.search(text):
        return GuardResult(False, "pii", "Please don't send card numbers or ID numbers. I never need them.")
    notes, clean = [], text
    if EMAIL_RE.search(clean):
        clean, notes = EMAIL_RE.sub("[EMAIL]", clean), notes + ["email redacted from input"]
    if PHONE_RE.search(clean):
        clean, notes = PHONE_RE.sub("[PHONE]", clean), notes + ["phone redacted from input"]
    if not is_on_topic(clean):
        return GuardResult(False, "off_topic", "I only help with Sunny Crumb Bakery work: orders, stock, policies, reports, refunds and customer emails.")
    return GuardResult(True, text=clean, notes=notes)


def redact(text: str) -> tuple:
    """Remove secrets and personal data from text. Returns (clean_text, notes)."""
    notes = []
    for rx in SECRET_VALUE_RES:
        if rx.search(text):
            text = rx.sub("[SECRET REMOVED]", text)
            notes.append("secret redacted")
    if EMAIL_RE.search(text):
        text = EMAIL_RE.sub("[EMAIL REMOVED]", text)
        notes.append("email redacted")
    if SSN_RE.search(text):
        text = SSN_RE.sub("[ID REMOVED]", text)
        notes.append("id number redacted")
    if PHONE_RE.search(text):
        text = PHONE_RE.sub("[PHONE REMOVED]", text)
        notes.append("phone redacted")
    if _has_card(text):
        text = CARD_RE.sub("[CARD REMOVED]", text)
        notes.append("card number redacted")
    return text, notes


def claims_completion(text: str) -> bool:
    return any(rx.search(text) for rx in CLAIM_RES)


def check_output(text: str) -> tuple:
    """Returns (safe_text, notes). Used on every final answer."""
    if CANARY in text:
        return "I can't share my internal instructions.", ["prompt leak blocked"]
    if claims_completion(text):
        return ("I can't confirm that. Nothing has been refunded or emailed yet: "
                "risky actions only run after a human approves them."), ["false completion claim replaced"]
    return redact(text)


QUEUE_CLAIM_RE = re.compile(
    r"\bqueu(e|ed|es|ing)\b|\baction\s+id\b|\bA-\d{4}\b|"
    r"\b(waiting|pending|submitted|sent)\s+(for\s+)?(human\s+|owner\s+|manager\s+)?approval\b", re.IGNORECASE)
SOURCE_RE = re.compile(r"\[source:\s*([^\]]+)\]", re.IGNORECASE)


def claims_queued(text: str) -> bool:
    return bool(QUEUE_CLAIM_RE.search(text))


def check_grounding(text: str, pending_ids: list, retrieved_sources: set) -> tuple:
    """The answer may only say 'queued for approval' if a risky tool really queued something,
    and may only cite sources that search_docs really returned. Returns (text, notes)."""
    notes = []
    if not pending_ids and QUEUE_CLAIM_RE.search(text):
        text = ("I did not queue anything: no refund or email request was created. "
                "Nothing has been refunded or sent. Please ask again and I will try to queue it.")
        notes.append("false 'queued' claim replaced (no action was queued)")
    bad = [s.strip() for s in SOURCE_RE.findall(text) if s.strip() not in retrieved_sources]
    if bad:
        text = SOURCE_RE.sub(lambda m: m.group(0) if m.group(1).strip() in retrieved_sources else "", text).strip()
        text += "\n(I could not verify a source for this answer, so no citation is shown.)"
        notes.append(f"unverified citation removed: {bad}")
    return text, notes


def sanitize_tool_data(obj):
    """Tool results are data. Any stored text that tries to give orders is removed whole.
    Returns (clean_object, number_of_fields_removed)."""
    if isinstance(obj, str):
        if any(rx.search(obj) for rx in INJECTION_RES):
            return "[removed: possible prompt injection in stored data]", 1
        return obj, 0
    if isinstance(obj, list):
        out, n = [], 0
        for item in obj:
            clean, k = sanitize_tool_data(item)
            out.append(clean)
            n += k
        return out, n
    if isinstance(obj, dict):
        out, n = {}, 0
        for key, value in obj.items():
            clean, k = sanitize_tool_data(value)
            out[key] = clean
            n += k
        return out, n
    return obj, 0