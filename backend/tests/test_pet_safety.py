"""Whether plants are a problem for cats and dogs, and how the app says so."""

from pathlib import Path

import pytest
import yaml

import house_plants
from house_plants.pets import PAGES, REVIEW, pet_safety

DATA = yaml.safe_load(
    (Path(house_plants.__file__).parent / "pets.yaml").read_text(encoding="utf-8")
)


def verdicts(scientific_name):
    found = pet_safety(scientific_name)
    return (found.cats, found.dogs) if found else None


def test_every_entry_makes_sense():
    keys = [house_plants._species_key(name) for name in DATA]
    assert len(keys) == len(set(keys))
    for name, entry in DATA.items():
        assert not entry.keys() - {"cats", "dogs", "page"}, name
        assert entry.keys() & {"cats", "dogs"}, name
        for pet in ("cats", "dogs"):
            assert entry.get(pet) in (None, "deadly", "toxic", "safe"), name


def test_a_genus_is_only_safe_if_all_we_know_of_it_is():
    for name, entry in DATA.items():
        genus = DATA.get(name.split()[0], {})
        for pet in ("cats", "dogs"):
            if genus.get(pet) == "safe":
                assert entry.get(pet) == "safe", name
            # The page of a species can know better, but not the other way around
            if genus.get(pet) == "deadly":
                assert entry.get(pet) == "deadly", name


@pytest.mark.parametrize(
    "scientific_name,expected",
    [
        ("Monstera deliciosa", ("toxic", "toxic")),
        ("Chlorophytum comosum", ("safe", "safe")),
        ("Lilium longiflorum", ("deadly", "safe")),  # from its genus
        ("Hemerocallis 'Stella de Oro'", ("deadly", "safe")),
        ("Cycas revoluta", ("deadly", "deadly")),
        ("Nerium oleander", ("deadly", "deadly")),
        # The other names of the same species
        ("Sansevieria trifasciata", ("toxic", "toxic")),
        ("Dracaena trifasciata 'Laurentii'", ("toxic", "toxic")),
        ("Saintpaulia ionantha", ("safe", "safe")),
        # Morning glories are toxic, so this one is not called safe
        ("Ipomoea batatas", ("toxic", "toxic")),
        # Safe is only said of the species it was said of
        ("Peperomia obtusifolia", ("safe", "safe")),
        ("Peperomia polybotrya", None),
        # The sources don't agree, or don't say
        ("Fatsia japonica", None),
        ("Persea americana", None),
        ("Quercus robur", None),
        ("Lily", None),
        ("", None),
        (None, None),
    ],
)
def test_what_we_know(scientific_name, expected):
    assert verdicts(scientific_name) == expected


def test_it_says_who_says_so():
    monstera, croton = (
        pet_safety("Monstera deliciosa"),
        pet_safety("Codiaeum variegatum"),
    )
    assert monstera.source == "NC State Extension"
    assert monstera.source_url == f"{PAGES}monstera-deliciosa/"
    assert croton.source_url == REVIEW[1]


# ── In the app ───────────────────────────────────────────────────────────────


def test_plants_say_so_and_follow_their_species(client, auth_headers):
    body = {"name": "Monty", "species": "Monstera deliciosa"}
    plant = client.post("/plants/", json=body, headers=auth_headers).json()
    assert plant["pets"]["cats"] == plant["pets"]["dogs"] == "toxic"
    url = f"/plants/{plant['id']}"
    r = client.patch(url, json={"species": "Goeppertia makoyana"}, headers=auth_headers)
    assert r.json()["pets"]["cats"] == "safe"
    client.patch(url, json={"species": ""}, headers=auth_headers)
    assert client.get(url, headers=auth_headers).json()["pets"] is None
    assert client.get("/plants/", headers=auth_headers).json()[0]["pets"] is None


def test_the_search_says_so(client, auth_headers):
    url = "/plants/species/search?q=sago palm"
    first = client.get(url, headers=auth_headers).json()[0]
    assert first["pets"]["dogs"] == "deadly"
    r = client.get(f"/plants/species/{first['id']}?source=guide", headers=auth_headers)
    assert r.json()["pets"] == first["pets"]
