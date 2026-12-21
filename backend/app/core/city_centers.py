"""Approximate city-centre reference points, keyed by casefolded city name.

These are NOT user delivery locations. They are used only when a profile gives a city and
nothing more precise is known, and responses label such estimates as approximations.

APPROXIMATE AND NOT INDEPENDENTLY VERIFIED.

Source: approximate coordinates supplied in the Phase 3 project brief, treated as
OpenStreetMap references. (c) OpenStreetMap contributors, ODbL,
https://www.openstreetmap.org/copyright. Verify them against OSM before relying on them.
"""

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9767936, 77.5900820),
    "mumbai": (19.03642, 72.85947),
    "delhi": (28.6566563, 77.1323165),
    "hyderabad": (17.366, 78.476),
    "chennai": (13.09, 80.27),
    "pune": (18.5203, 73.8567),
}
