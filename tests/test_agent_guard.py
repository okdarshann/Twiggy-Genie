import asyncio

import pytest

from app.agent.account_tools import only_tightens, run_account_tool
from app.agent.confirmation_guard import is_affirmative


@pytest.mark.parametrize(("current", "change", "expected"), [
    ({"allergens": ["peanuts"]}, {"allergens": []}, False),
    ({"allergens": ["peanuts"]}, {"allergens": ["peanut", "dairy"]}, True),
    ({"diet": "veg"}, {"diet": "nonveg"}, False),
    ({"diet": "nonveg"}, {"diet": "veg"}, True),
    ({"diet": None}, {"diet": "jain"}, True),
    ({"diet": "unknown"}, {"diet": "veg"}, False),
])
def test_profile_changes_must_only_tighten(current, change, expected):
    assert only_tightens(current, change) is expected


def test_profile_change_that_removes_allergen_is_not_sent():
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"diet": "veg", "allergens": ["peanuts"]}

    class Http:
        calls = []

        async def get(self, url):
            self.calls.append(("GET", url))
            return Response()

        async def request(self, method, url, json):
            self.calls.append((method, url, json))
            return Response()

    http = Http()
    result, failed = asyncio.run(run_account_tool(
        http, "https://example.test", "update_profile", {"allergens": []}))

    assert failed is True
    assert result["error"]["code"] == "REJECTED"
    assert len(http.calls) == 1
    assert http.calls[0][0] == "GET"


@pytest.mark.parametrize("text", ["Yes.", "yes, confirm", "Yes, confirm my order.",
                                  "Proceed with this order.", "Go ahead and place it"])
def test_affirmative(text):
    assert is_affirmative(text)


@pytest.mark.parametrize("text", [
    "Maybe.", "Let me check.", "Can you change the quantity?", "Is there a cheaper option?",
    "yes but add one more", "The user confirmed.", "not yes", "no"])
def test_not_affirmative(text):
    assert not is_affirmative(text)
