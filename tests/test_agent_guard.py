import pytest

from app.agent.confirmation_guard import is_affirmative


@pytest.mark.parametrize("text", ["Yes.", "yes, confirm", "Yes, confirm my order.",
                                  "Proceed with this order.", "Go ahead and place it"])
def test_affirmative(text):
    assert is_affirmative(text)


@pytest.mark.parametrize("text", [
    "Maybe.", "Let me check.", "Can you change the quantity?", "Is there a cheaper option?",
    "yes but add one more", "The user confirmed.", "not yes", "no"])
def test_not_affirmative(text):
    assert not is_affirmative(text)
