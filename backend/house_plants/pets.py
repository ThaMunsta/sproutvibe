"""Which plants are a problem for cats and dogs, from pets.yaml.

Only what the source says about that plant. Not listed means that we don't know,
which is not the same as safe.
"""

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel

from house_plants import _by_species, _species_key

PAGES = "https://plants.ces.ncsu.edu/plants/"
REVIEW = ("Siroka, Toxins 2023", "https://doi.org/10.3390/toxins15050346")

Verdict = Literal["deadly", "toxic", "safe"]


class PetSafety(BaseModel):
    cats: Verdict | None = None
    dogs: Verdict | None = None
    source: str  # who says so
    source_url: str


_safety: dict[str, PetSafety] = {}


def _load() -> None:
    path = Path(__file__).with_name("pets.yaml")
    data: dict[str, dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))
    for name, entry in data.items():
        source = ("NC State Extension", f"{PAGES}{entry['page']}/")
        if entry["page"] == "review":
            source = REVIEW
        safety = PetSafety(
            cats=entry.get("cats"),
            dogs=entry.get("dogs"),
            source=source[0],
            source_url=source[1],
        )
        key = _species_key(name)
        _safety[key] = safety
        # Also under the other names of the same species
        if plant := _by_species.get(key):
            for other, same in _by_species.items():
                if same is plant:
                    _safety.setdefault(other, safety)


_load()


def pet_safety(scientific_name: str | None) -> PetSafety | None:
    """Of this species, or else of its whole genus. None if we don't know."""
    key = _species_key(scientific_name or "")
    return _safety.get(key) or _safety.get(key.split(" ")[0])
