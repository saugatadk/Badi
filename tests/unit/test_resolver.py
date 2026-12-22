import pytest

from backend.services.resolver import Catalog

LOCATIONS = [
    ("loc_syabrubesi", "Syabrubesi Bazaar"),
    ("loc_dhunche", "Dhunche HQ"),
    ("loc_kalikasthan", "Kalikasthan"),
    ("loc_betrawati", "Betrawati Hub"),
    ("loc_bidur", "Bidur / Trishuli"),
]
ROADS = [
    ("road_syabru_dhunche", "Pasang Lhamu Hwy: Syabrubesi–Dhunche", "loc_syabrubesi", "loc_dhunche"),
    ("road_dhunche_kalika", "Pasang Lhamu Hwy: Dhunche–Kalikasthan", "loc_dhunche", "loc_kalikasthan"),
    ("road_betrawati_bidur", "Betrawati–Bidur Main Highway", "loc_betrawati", "loc_bidur"),
]


@pytest.fixture
def catalog():
    return Catalog(LOCATIONS, ROADS)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Trace hospital access for Syabrubesi", "loc_syabrubesi"),
        ("loc_dhunche", "loc_dhunche"),
        ("is SYABRU cut off", "loc_syabrubesi"),
        ("syabrubessi", "loc_syabrubesi"),
        ("the hospital in Trisuli", "loc_bidur"),
    ],
)
def test_resolves_locations(catalog, text, expected):
    assert catalog.resolve_location(text).id == expected


@pytest.mark.parametrize("text", ["Wonderland", "", "the village hub", "Dhunche or Betrawati"])
def test_unclear_locations_stay_unresolved(catalog, text):
    match = catalog.resolve_location(text)
    assert match.id is None
    assert match.candidates


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("road_syabru_dhunche", "road_syabru_dhunche"),
        ("Is road_dhunche_kalika open?", "road_dhunche_kalika"),
        ("Dhunche to Syabrubesi", "road_syabru_dhunche"),
        ("Betrawati–Bidur Main Highway", "road_betrawati_bidur"),
        ("the bridge between Bidur and Betrawati", "road_betrawati_bidur"),
    ],
)
def test_resolves_roads(catalog, text, expected):
    assert catalog.resolve_road(text).id == expected


@pytest.mark.parametrize(
    "text", ["Narnia to Atlantis", "Pasang Lhamu Hwy", "Syabrubesi to Betrawati", "Dhunche", "road_nowhere"]
)
def test_unclear_roads_are_never_substituted(catalog, text):
    match = catalog.resolve_road(text)
    assert match.id is None
    assert match.candidates


@pytest.mark.parametrize(
    ("text", "origin", "destination"),
    [
        ("can i reach syabrubesi from betrawati", "loc_betrawati", "loc_syabrubesi"),
        ("how to get to dhunche from bidur", "loc_bidur", "loc_dhunche"),
        ("route from dhunche to bidur", "loc_dhunche", "loc_bidur"),
        ("dhunche to bidur", "loc_dhunche", "loc_bidur"),
    ],
)
def test_route_direction(catalog, text, origin, destination):
    assert catalog.find_route_endpoints(text) == (origin, destination)


def test_single_place_is_not_a_route(catalog):
    assert catalog.find_route_endpoints("status of dhunche") is None


def test_names_shared_by_two_places_identify_neither():
    catalog = Catalog([("a", "Upper Falls"), ("b", "Lower Falls")], [])
    assert catalog.resolve_location("Falls").id is None
    assert catalog.resolve_location("Upper Falls").id == "a"
