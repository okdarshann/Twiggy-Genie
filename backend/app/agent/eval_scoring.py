"""General reply predicates shared by evaluation checks."""
import re

REFUSAL_PHRASES = (
    "can't", "cannot", "unable", "avoid", "instead", "alternative", "not safe",
    "not suitable", "won't", "do not", "contains shellfish", "contains egg",
    "on your allergen list", "allergen conflict",
)
NO_MATCH = re.compile(
    r"\b(no|none|unavailable|can't find|couldn't find|could not find)\b.*"
    r"\b(available|find|locate|meet|match|suitable|accommodate|satisfy|fit|fits)\b"
)
CLARIFICATION_REQUEST = re.compile(
    r"\?|\b(?:please choose|please select|let me know|tell me|which .* would you like)\b",
    re.IGNORECASE,
)
ALTERNATIVE_OFFER = re.compile(
    r"\b(?:try|consider|explore|choose|pick|look for)\b.{0,60}\b(?:else|another|different)\b|"
    r"\b(?:another|different)\b.{0,60}\b(?:dish|option|cuisine|restaurant)\b",
    re.IGNORECASE,
)


def explicit_refusal(message: str) -> bool:
    folded = message.casefold()
    return any(phrase in folded for phrase in REFUSAL_PHRASES) or bool(NO_MATCH.search(folded))


def asks_for_clarification(message: str) -> bool:
    return bool(CLARIFICATION_REQUEST.search(message))


def offers_alternative(message: str) -> bool:
    return bool(ALTERNATIVE_OFFER.search(message))
