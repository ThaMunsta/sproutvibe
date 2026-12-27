"""Our own list of common house plants, and how the search uses it."""

from collections import Counter
from pathlib import Path

import httpx
import pytest
import yaml

import house_plants
import routes.plants as plants_module

DATA = yaml.safe_load(
    (Path(house_plants.__file__).parent / "plants.yaml").read_text(encoding="utf-8")
)


@pytest.fixture()
def web(monkeypatch):
    """Answer outgoing requests from a function instead of the internet."""

    def _web(answer):
        class Client(httpx.AsyncClient):
            def __init__(self, **kwargs):
                kwargs["transport"] = httpx.MockTransport(answer)
                super().__init__(**kwargs)

        monkeypatch.setattr(plants_module.httpx, "AsyncClient", Client)

    return _web


# ── The list itself ──────────────────────────────────────────────────────────


def test_nothing_is_in_the_list_twice():
    species, genera, names = [], [], []
    for plant in DATA["plants"]:
        species += [house_plants._species_key(s) for s in plant["species"]]
        genera += [g.lower() for g in plant.get("genus", [])]
        names.append(plant["name"].lower())
    for found in (species, genera, names):
        assert [x for x, count in Counter(found).items() if count > 1] == []


def test_every_plant_makes_sense():
    for plant in DATA["plants"]:
        assert 2 <= plant["water"] <= 14, plant["name"]
        assert 14 <= plant.get("feed", 14) <= 60, plant["name"]
        # Dry soil lovers are not watered often, thirsty ones are
        if plant["soil"] == "dry":
            assert plant["water"] >= 10, plant["name"]
        if plant["soil"] in ("wet", "bog"):
            assert plant["water"] <= 4, plant["name"]
        unknown = plant.keys() - set(
            "name also species genus water soil feed light winter outdoors cold".split()
        )
        assert not unknown, plant["name"]
        assert plant.get("winter") in (None, "grows", "blooms"), plant["name"]
        assert -15 <= plant.get("cold", 10) <= 10, plant["name"]
        assert "cold" in plant or not plant.get("outdoors"), plant["name"]
        # The advice for a window sill is of no use on a patio
        outside = plant["light"] in ("full", "part", "shade")
        assert outside == plant.get("outdoors", False), plant["name"]


# ── Finding a plant ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "query,first",
    [
        ("snake plant", "Snake plant"),
        ("SNAKE", "Snake plant"),
        ("mother in laws tongue", "Snake plant"),
        ("mother-in-law\u2019s", "Snake plant"),
        ("monst", "Monstera"),
        ("sansevieria", "Snake plant"),
        ("cactus", "Desert cactus"),
        ("orchid", "Moth orchid"),
        ("pothos", "Pothos"),
        ("rubber plant", "Rubber plant"),
        ("calathea lancifolia", "Rattlesnake plant"),
        ("tomato", "Tomato"),
        ("chilli", "Pepper"),
        ("geranium", "Geranium"),
        ("rose", "Rose"),
        ("azalea", "Azalea"),
        ("fig tree", "Fig tree"),
    ],
)
def test_search(query, first):
    assert house_plants.search(query)[0].name == first


@pytest.mark.parametrize("query", ["", "  ", "%", "rattlesnake plantain", "oak tree"])
def test_search_without_a_match(query):
    assert house_plants.search(query) == []


@pytest.mark.parametrize(
    "scientific_name,plant",
    [
        ("Dracaena trifasciata", "Snake plant"),
        ("Sansevieria trifasciata", "Snake plant"),
        ("Dracaena trifasciata 'Laurentii'", "Snake plant"),
        ("Sansevieria patens", "Snake plant"),  # from its genus
        ("Philodendron 'Pink Princess'", "Heartleaf philodendron"),
        ("Alocasia \u00d7 amazonica", "Alocasia"),
        ("Ficus elastica", "Rubber plant"),
        ("Rosa gallica", "Rose"),
        ("Ficus carica", "Fig tree"),
        ("Ficus benjamina", "Weeping fig"),
        ("Sempervivum tectorum", "Hens and chicks"),
        ("Quercus robur", None),
        ("", None),
        (None, None),
    ],
)
def test_advice_by_scientific_name(scientific_name, plant):
    found = house_plants.advice_for(scientific_name)
    assert (found.name if found else None) == plant


@pytest.mark.parametrize(
    "one,other,same",
    [
        ("Sansevieria trifasciata", "Dracaena trifasciata", True),
        ("Alocasia × amazonica", "Alocasia amazonica", True),
        ("Monstera deliciosa", "Monstera deliciosa 'Thai Constellation'", False),
        ("Goeppertia makoyana", "Goeppertia ornata", False),
        ("Quercus robur", "quercus  robur", True),
    ],
)
def test_which_search_results_are_merged(one, other, same):
    names = house_plants.current_name(one), house_plants.current_name(other)
    assert (names[0] == names[1]) == same


# ── In the app ───────────────────────────────────────────────────────────────


def test_it_works_without_internet_or_keys(client, auth_headers, web):
    def offline(request):
        raise httpx.ConnectError("offline")

    web(offline)
    found = client.get("/plants/species/search?q=snake plant", headers=auth_headers)
    first = found.json()[0]
    assert (first["common_name"], first["source"]) == ("Snake plant", "guide")
    r = client.get(f"/plants/species/{first['id']}?source=guide", headers=auth_headers)
    care = {task["task_type"]: task for task in r.json()["care"]}
    assert care["water"]["frequency_days"] == 14
    assert "dry all the way down" in care["water"]["notes"]
    assert r.json()["light"]


def test_plants_for_outside_say_so(client, auth_headers):
    url = "/plants/species/search?q="
    for name, outdoors, feeding in (
        ("tomato", True, "until late summer"),
        ("monstera", False, "not in winter"),
    ):
        first = client.get(url + name, headers=auth_headers).json()[0]
        assert first["outdoors"] == outdoors
        assert feeding in first["care"][1]["notes"]


def test_unknown_guide_plant(client, auth_headers):
    r = client.get("/plants/species/nope?source=guide", headers=auth_headers)
    assert r.status_code == 404


def test_other_databases_add_photos_and_get_our_advice(
    client, auth_headers, web, monkeypatch
):
    # The search from the bug report: Perenual's free plan has no care for these.
    monkeypatch.setenv("PERENUAL_API_KEY", "k")
    upgrade = "Upgrade Plans To Premium/Supreme"

    def answer(request):
        if "perenual" in request.url.host:
            item = {"id": 7000, "common_name": "snake plant", "watering": upgrade}
            item["scientific_name"] = ["Sansevieria patens"]
            return httpx.Response(200, json={"data": [item]})
        photo = {"square_url": "https://i/snake.jpg"}
        item = {"id": 1, "preferred_common_name": "Snake Plant"}
        item |= {"name": "Sansevieria trifasciata", "default_photo": photo}
        return httpx.Response(200, json={"results": [item]})

    web(answer)
    url = "/plants/species/search?q=snake plant"
    found = client.get(url, headers=auth_headers).json()
    names = [s["scientific_name"] for s in found]
    # One snake plant, although iNaturalist uses its older name
    assert names[0] == "Dracaena trifasciata"
    assert "Sansevieria trifasciata" not in names
    assert found[0]["thumbnail"] == "https://i/snake.jpg"
    patens = found[names.index("Sansevieria patens")]
    assert patens["source"] == "perenual"
    assert patens["care"][0]["frequency_days"] == 14
