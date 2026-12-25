"""Deterministic reading of the user's own words. The model has no say here."""
import re

_YES = re.compile(
    r"(yes|yes please|yes confirm|yes place it|yes place the order|yes confirm (my|the|this) order|"
    r"confirm|confirm order|confirm (my|the|this) order|place (the|my|this) order|"
    r"proceed|proceed with (the|this|my) order|go ahead|go ahead and place (it|the order)|"
    r"pay bill|pay the bill|pay my bill|pay bill on delivery)"
)
_NO = re.compile(r"(no|nope|no thanks|cancel|stop|don'?t|don'?t order|do not place (it|the order))")


def _normal(message: str) -> str:
    return " ".join(re.sub(r"[.,!]", " ", message.lower().replace("’", "'")).split())


def is_affirmative(message: str) -> bool:
    """Whole-message match only, so "yes but change it" or "yes?" never confirms."""
    return _YES.fullmatch(_normal(message)) is not None


def is_negative(message: str) -> bool:
    return _NO.fullmatch(_normal(message)) is not None
