"""Care advice for common house, balcony and patio plants, from plants.yaml.

It works without API keys or internet, and covers what people actually have at
home. The plant databases know far more species, but mostly not their care.
"""

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from ai.care import CareTask

FEEDING = "At half the dose on the label, and not in winter."
FEEDING_ALL_YEAR = "While it is growing, at half the dose on the label."
FEEDING_OUTDOORS = "At the dose on the label, from spring until late summer."


class HousePlant(BaseModel):
    id: str
    name: str
    species: str  # the current scientific name
    light: str
    care: list[CareTask]
    winter_stretch: float  # how much longer to wait between waterings
    feeds_in_winter: bool
    outdoors: bool  # mostly grown outside
    coldest: int  # night it can be outside, in °C


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", re.sub(r"['’]", "", text.lower()))


def _species_key(scientific_name: str) -> str:
    """Genus and species, without hybrid signs, varieties and cultivars."""
    words = re.findall(r"[a-z-]+", re.sub(r"['‘\"].*", "", scientific_name.lower()))
    return " ".join([word for word in words if word != "x"][:2])


_by_id: dict[str, HousePlant] = {}
_by_species: dict[str, HousePlant] = {}
_by_genus: dict[str, HousePlant] = {}
_searchable: list[tuple[list[list[str]], HousePlant]] = []


def _feeding(entry: dict[str, Any]) -> str:
    if entry.get("outdoors"):
        return FEEDING_OUTDOORS
    return FEEDING_ALL_YEAR if entry.get("winter") == "grows" else FEEDING


def _load() -> None:
    path = Path(__file__).with_name("plants.yaml")
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for entry in data["plants"]:
        winter = entry.get("winter")
        care = [
            CareTask(
                task_type="water",
                frequency_days=entry["water"],
                notes=data["soil"][entry["soil"]],
            )
        ]
        if "feed" in entry:
            care.append(
                CareTask(
                    task_type="fertilize",
                    frequency_days=entry["feed"],
                    notes=_feeding(entry),
                )
            )
        plant = HousePlant(
            id="-".join(_words(entry["name"])),
            name=entry["name"],
            species=entry["species"][0],
            light=data["light"][entry["light"]],
            care=care,
            winter_stretch=1 if winter else data["winter"][entry["soil"]],
            feeds_in_winter=winter == "grows",
            outdoors=entry.get("outdoors", False),
            coldest=entry.get("cold", 5 if entry["soil"] == "dry" else 10),
        )
        _by_id[plant.id] = plant
        for species in entry["species"]:
            _by_species[_species_key(species)] = plant
        for genus in entry.get("genus", []):
            _by_genus[genus.lower()] = plant
        names = [entry["name"], *entry.get("also", []), *entry["species"]]
        _searchable.append(([_words(name) for name in names], plant))


_load()


def get(plant_id: str) -> HousePlant | None:
    return _by_id.get(plant_id)


def current_name(scientific_name: str) -> str:
    """The same for every name a species goes by: snake plants have had two.

    Varieties and cultivars keep their own name, they are plants of their own.
    """
    name = " ".join(scientific_name.lower().replace("×", " ").split())
    plant = _by_species.get(name)
    return plant.species.lower() if plant else name


def advice_for(scientific_name: str | None) -> HousePlant | None:
    """The plant itself, or else a close relative with the same needs."""
    key = _species_key(scientific_name or "")
    return _by_species.get(key) or _by_genus.get(key.split(" ")[0])


def search(query: str, limit: int = 8) -> list[HousePlant]:
    """Plants with a name that has all these words, or the start of them."""
    wanted = _words(query)
    if not wanted:
        return []
    found = []
    for names, plant in _searchable:
        matches = [
            # A name that is just that, then its usual name, then the shortest
            (name != wanted, position > 0, len(name))
            for position, name in enumerate(names)
            if all(any(word.startswith(w) for word in name) for w in wanted)
        ]
        if matches:
            found.append((min(matches), plant))
    found.sort(key=lambda match: match[0])
    return [plant for _, plant in found[:limit]]
