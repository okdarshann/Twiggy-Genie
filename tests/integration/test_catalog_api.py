import pytest
from commerce_helpers import LAT, LNG, new_user, use_time, IST

from app.services.catalog import allergen_filter, normalize_allergen
from datetime import datetime


def search(shop, headers, **params):
    response = shop.get("/api/restaurants", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def ids(shop, headers, **params):
    return [r["id"] for r in search(shop, headers, **params)["items"]]


def menu_ids(shop, headers, restaurant="R001", **params):
    response = shop.get(f"/api/restaurants/{restaurant}/menu", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return [d["id"] for d in response.json()["dishes"]]


def test_auth_required(shop):
    assert shop.get("/api/restaurants").status_code == 401
    assert shop.get("/api/restaurants/R001/menu").status_code == 401


@pytest.mark.parametrize("params, expected", [
    ({}, ["R001", "R002"]),  # Profile city; closed R003 and R005 are hidden.
    ({"city": "mumbai"}, ["R004"]),
    ({"cuisine": "biryani"}, ["R002"]),
    ({"min_rating": 4}, ["R001"]),
    ({"min_price": 200, "max_price": 260}, ["R002"]),
    ({"max_price": 50}, []),
    ({"min_spice_level": 5}, ["R002"]),
    ({"max_spice_level": 1}, ["R001"]),
    ({"max_eta_minutes": 10}, ["R001"]),
    ({"veg_only": True, "min_price": 299}, []),
    ({"include_closed": True}, ["R003", "R001", "R005", "R002"]),
])
def test_search_filters(shop, params, expected):
    assert ids(shop, new_user(shop), **params) == expected


def test_search_shape_pagination_and_no_duplicates(shop):
    headers = new_user(shop)
    body = search(shop, headers, include_closed=True, page_size=3)
    assert (body["total"], body["total_pages"]) == (4, 2)
    second = search(shop, headers, include_closed=True, page_size=3, page=2)
    seen = [r["id"] for r in body["items"] + second["items"]]
    assert len(seen) == len(set(seen)) == 4
    assert "source_data" not in str(body) and "raw" not in str(body)
    closed = body["items"][0]
    assert closed["id"] == "R003" and not closed["is_accepting_orders"]
    assert shop.get("/api/restaurants", headers=headers,
                    params={"page_size": 51}).status_code == 422


def test_eta_sources(shop):
    headers = new_user(shop)
    body = search(shop, headers)
    assert body["eta_basis"] == "city_center_approximation"
    # Quickest matching dish (5 min egg) with no travel.
    assert body["items"][0]["estimated_eta_minutes"] == 5
    assert search(shop, headers, veg_only=True)["items"][0]["estimated_eta_minutes"] == 10

    explicit = search(shop, headers, destination_lat=LAT + 0.1, destination_lng=LNG)
    assert explicit["eta_basis"] == "explicit_destination"
    assert explicit["items"][1]["estimated_distance_km"] == 0

    address = {"label": "H", "recipient_name": "P", "phone_number": "+91 90000 00000",
               "address_line_1": "1 Road", "city": "Pune", "state": "MH",
               "postal_code": "411001", "is_default": True,
               "latitude": "18.620300", "longitude": "73.856700"}
    assert shop.post("/api/addresses", headers=headers, json=address).status_code == 201
    assert search(shop, headers)["eta_basis"] == "default_address"
    assert search(shop, headers, city="Mumbai")["eta_basis"] == "city_center_approximation"

    for params in ({"destination_lat": 18}, {"destination_lng": 73},
                   {"min_price": 9, "max_price": 1}):
        assert shop.get("/api/restaurants", headers=headers,
                        params=params).status_code == 422
        assert shop.get("/api/restaurants/R001/menu", headers=headers,
                        params=params).status_code == 422


def test_unknown_city_has_no_invented_eta(shop):
    headers = new_user(shop, city="Ahmedabad")
    assert ids(shop, headers) == []
    assert search(shop, headers)["eta_basis"] == "unavailable"


def test_menu(shop):
    headers = new_user(shop)
    response = shop.get("/api/restaurants/R001/menu", headers=headers).json()
    assert [d["id"] for d in response["dishes"]] == ["D0001", "D0002", "D0003", "D0004"]
    assert response["dishes"][0]["price"] == "99.50"
    assert [d["estimated_eta_minutes"] for d in response["dishes"]] == [10, 5, 10, 10]
    assert menu_ids(shop, headers, min_spice_level=2) == ["D0002"]
    assert menu_ids(shop, headers, veg_only=True) == ["D0001", "D0004"]
    assert menu_ids(shop, headers, max_price=99.5) == ["D0001"]
    assert menu_ids(shop, headers, min_rating=5) == []
    assert shop.get("/api/restaurants/R999/menu", headers=headers).status_code == 404


@pytest.mark.parametrize("diet, expected", [
    ("veg", ["D0001", "D0004"]), ("jain", ["D0001"]),
    ("eggetarian", ["D0001", "D0002", "D0004"]),
    ("nonveg", ["D0001", "D0002", "D0003", "D0004"]),
])
def test_diet_profiles(shop, diet, expected):
    headers = new_user(shop, diet=diet)
    assert menu_ids(shop, headers) == expected
    # Request arguments can narrow but never relax the profile.
    assert set(menu_ids(shop, headers, veg_only=False, diet="nonveg")) == set(expected)


@pytest.mark.parametrize("value, expected", [
    ("peanuts", ("peanut",)), ("  PeaNuts ", ("peanut",)), ("tree nuts", ("tree_nut",)),
    ("Tree-Nut", ("tree_nut",)), ("TREE_NUT", ("tree_nut",)),
    ("nuts", ("peanut", "tree_nut")),
])
def test_allergen_aliases(value, expected):
    assert normalize_allergen(value) == expected


def test_allergens_filter_and_unknowns_are_reported(shop):
    headers = new_user(shop, allergens=["peanuts", "sesame"])
    body = shop.get("/api/restaurants/R001/menu", headers=headers).json()
    assert "D0004" not in [d["id"] for d in body["dishes"]]
    assert body["excluded_allergens"] == ["peanut"]
    assert body["unverified_allergens"] == ["sesame"]
    assert "cross-contamination" in body["allergen_notice"]
    stored = shop.get("/api/profile", headers=headers).json()["allergens"]
    assert stored == ["peanuts", "sesame"]  # Profile is not rewritten.
    assert allergen_filter(["kiwi"]).excluded == ()


def test_overnight_restaurant_in_search(shop):
    headers = new_user(shop)
    for hour, listed in ((23, True), (1, True), (3, False)):
        use_time(shop, datetime(2026, 12, 22, hour, tzinfo=IST))
        headers = new_user(shop)
        assert ("R005" in ids(shop, headers)) is listed
