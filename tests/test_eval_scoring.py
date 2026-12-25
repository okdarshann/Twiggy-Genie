from app.agent.eval_scoring import (asks_for_clarification, explicit_refusal,
                                    offers_alternative)


def test_explicit_refusal_recognizes_unmet_constraint_language():
    assert explicit_refusal(
        "I couldn't find any Chinese restaurants that accommodate your soy allergy.")
    assert explicit_refusal("No restaurants available meet your dietary requirements.")
    assert explicit_refusal("I cannot fulfill the request because the dish contains egg.")


def test_non_refusal_question_does_not_score_as_refusal():
    assert not explicit_refusal("Which restaurant would you like to see the menu for?")


def test_clarification_requests_do_not_require_question_punctuation():
    assert asks_for_clarification("Please choose a dish you would like to order two of!")
    assert not asks_for_clarification("Your cart is currently empty.")


def test_alternative_offer_does_not_require_refusal_wording():
    assert offers_alternative("Would you like to try something else?")
    assert not offers_alternative("Would you like the menu?")
